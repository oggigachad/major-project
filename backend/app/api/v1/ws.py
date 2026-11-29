"""Live update channel and connection manager.

Delivers changes to every signed-in client that is allowed to see them:
- candidate stage changes, shortlist toggles, and new applicant ingestions
- job creations and screening updates
- dynamic AI insights and real-time notification broadcasts
- client ping/pong heartbeats and on-demand stat refreshes
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from app.core.config import get_settings
from app.core.security import verify_access_token
from app.db import mongo as mongo_mod

log = logging.getLogger("evalix.ws")
settings = get_settings()

router = APIRouter(tags=["websocket"])


# Events a candidate account may receive, and only for its own record.
CANDIDATE_EVENTS = {
    "candidate:created",
    "candidate:updated",
    "candidate:stage",
    "candidate:deleted",
    "assessment:assigned",
    "assessment:started",
    "assessment:progress",
    "assessment:completed",
    "assessment:updated",
    "proctor:alert",
    "interview:assigned",
    "interview:started",
    "interview:message",
    "interview:completed",
}

# Public non-sensitive events that any connected role may receive.
PUBLIC_EVENTS = {
    "job:created",
    "job:updated",
    "job:deleted",
}

INSTANCE_ID = uuid.uuid4().hex
_redis_client: Optional[Any] = None


def set_redis(client: Optional[Any]) -> None:
    """Called once at startup so every broadcast also reaches other instances."""
    global _redis_client
    _redis_client = client


def _json_default(value: Any) -> Any:
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()
    return str(value)


class ConnectionManager:
    """Manages active WebSocket client connections and event broadcasting."""

    def __init__(self):
        self.active_connections: List[Tuple[WebSocket, Dict[str, Any]]] = []
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, claims: Dict[str, Any]) -> None:
        await websocket.accept()
        async with self._lock:
            self.active_connections.append((websocket, claims))
        log.info("ws: client connected (total active: %d)", len(self.active_connections))

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self.active_connections = [
                (connection, claims)
                for connection, claims in self.active_connections
                if connection is not websocket
            ]
        log.info("ws: client disconnected (remaining active: %d)", len(self.active_connections))

    @staticmethod
    def _can_receive(event_type: str, data: Any, claims: Dict[str, Any]) -> bool:
        role = (claims.get("role") or "").upper()
        if role != "CANDIDATE":
            # Staff receive only events matching their company_id, or explicit personal events
            if not isinstance(data, dict):
                return False
            sub = str(claims.get("sub") or "").strip()
            target_uid = str(data.get("target_user_id") or "").strip()
            if target_uid:
                return bool(sub and sub == target_uid)
            if event_type == "stats:updated" and str(data.get("scope") or "").lower() == "personal":
                owner_uid = str(data.get("userId") or data.get("owner") or "").strip()
                return bool(sub and owner_uid and sub == owner_uid)
            ev_comp = str(data.get("company_id") or data.get("companyId") or "").strip()
            staff_comp = str(claims.get("company_id") or "").strip()
            if ev_comp:
                return bool(staff_comp and ev_comp == staff_comp)
            # Events without company_id go to nobody except their explicit subject
            explicit_subject = str(
                data.get("userId") or data.get("owner") or data.get("target_user_id") or ""
            ).strip()
            return bool(sub and explicit_subject and sub == explicit_subject)

        if event_type in PUBLIC_EVENTS:
            return True
        if event_type not in CANDIDATE_EVENTS:
            return False
        if not isinstance(data, dict):
            return False
        subject = str(claims.get("sub") or "")
        email = str(claims.get("email") or "").lower()
        cand_obj = data.get("candidate") if isinstance(data.get("candidate"), dict) else {}
        identifiers = {
            str(data.get("id") or ""),
            str(data.get("candidate_id") or ""),
            str(data.get("user_id") or ""),
            str(data.get("userId") or ""),
            str(data.get("slug") or ""),
            str(cand_obj.get("id") or ""),
            str(cand_obj.get("user_id") or ""),
            str(cand_obj.get("userId") or ""),
            str(cand_obj.get("slug") or ""),
        }
        event_email = str(
            data.get("email")
            or data.get("candidate_email")
            or cand_obj.get("email")
            or ""
        ).lower()
        return subject in identifiers or bool(email and email == event_email)

    async def broadcast(self, event_type: str, data: Any) -> None:
        """Broadcast an event only to clients authorized for its subject."""
        payload = {
            "type": event_type,
            "data": data,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        # Serialise once. A payload that cannot be encoded must never be
        # mistaken for a dead connection and drop every listener.
        try:
            text = json.dumps(payload, default=_json_default)
        except Exception as exc:
            log.warning("ws: could not encode %s event: %s", event_type, exc)
            return

        stale: List[WebSocket] = []
        async with self._lock:
            connections = list(self.active_connections)

        for ws, claims in connections:
            if not self._can_receive(event_type, data, claims):
                continue
            try:
                await ws.send_text(text)
            except Exception as exc:
                log.debug("ws: failed to send to client, marking for removal: %s", exc)
                stale.append(ws)

        if stale:
            async with self._lock:
                self.active_connections = [
                    (connection, claims)
                    for connection, claims in self.active_connections
                    if connection not in stale
                ]


ws_manager = ConnectionManager()


async def broadcast_ws_event(event_type: str, data: Any, redis: Optional[Any] = None) -> None:
    """Deliver an event to local clients and publish it for other instances."""
    await ws_manager.broadcast(event_type, data)
    client = redis if redis is not None else _redis_client
    if client is not None:
        try:
            await client.publish(
                "evalix:events",
                json.dumps({"origin": INSTANCE_ID, "type": event_type, "data": data}, default=_json_default),
            )
        except Exception as exc:
            log.debug("ws: redis publish failed: %s", exc)


async def start_redis_pubsub_listener(redis_client) -> None:
    """Subscribes to Redis evalix:events channel and broadcasts across all connected WebSockets."""
    if redis_client is None:
        return
    try:
        pubsub = redis_client.pubsub()
        await pubsub.subscribe("evalix:events")
        log.info("ws: subscribed to redis pubsub channel 'evalix:events'")
        async for message in pubsub.listen():
            if message and message.get("type") == "message":
                try:
                    payload = json.loads(message.get("data", "{}"))
                    if payload.get("origin") == INSTANCE_ID:
                        continue  # already delivered locally
                    event_type = payload.get("type")
                    event_data = payload.get("data")
                    if event_type:
                        await ws_manager.broadcast(event_type, event_data)
                except Exception as exc:
                    log.debug("ws: redis pubsub message parse error: %s", exc)
    except asyncio.CancelledError:
        log.info("ws: redis pubsub listener cancelled")
    except Exception as exc:
        log.warning("ws: redis pubsub listener exited: %s", exc)


async def _session_alive(websocket: WebSocket, claims: Dict[str, Any]) -> bool:
    """False once the account signed out or its session was revoked."""
    redis = getattr(websocket.app.state, "redis", None)
    sid = claims.get("sid")
    if redis is not None and sid:
        try:
            if await redis.get(f"rev:{sid}") == "1":
                return False
        except Exception:
            pass
    db = getattr(websocket.app.state, "db", None)
    if db is not None and sid:
        row = await db.sessions.find_one({"id": sid, "revoked_at": None}, {"id": 1})
        return row is not None
    return True


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    # Validate origin if present (defense against Cross-Site WebSocket Hijacking)
    origin = websocket.headers.get("origin")
    if origin:
        try:
            from urllib.parse import urlparse
            origin_host = urlparse(origin).hostname or ""
        except Exception:
            await websocket.close(code=1008, reason="Origin not allowed")
            return
        host = websocket.headers.get("host", "").split(":")[0]
        if not (origin_host == host or origin.rstrip("/") in settings.frontend_origins_list):
            await websocket.close(code=1008, reason="Origin not allowed")
            return

    # Verify access cookie from handshake headers or token query parameter
    auth_token = websocket.cookies.get(settings.access_cookie)
    if not auth_token:
        # Check query params as fallback for custom WS clients
        auth_token = websocket.query_params.get("token")

    claims = verify_access_token(auth_token) if auth_token else None
    is_authenticated = claims is not None and bool(claims.get("sub"))

    if not is_authenticated:
        await websocket.close(code=1008, reason="Authentication required")
        return

    db = getattr(websocket.app.state, "db", None)
    if db is not None:
        session = await db.sessions.find_one({"id": claims["sid"], "revoked_at": None}, {"id": 1})
        user = await db.users.find_one(
            {"id": claims["sub"]}, {"id": 1, "company_id": 1, "company_domain": 1, "role": 1}
        )
        if not session or not user:
            await websocket.close(code=1008, reason="Session expired")
            return
        claims = dict(claims)
        claims["company_id"] = str(user.get("company_id") or "").strip()
        claims["company_domain"] = str(user.get("company_domain") or "").strip().lower()
        if user.get("role"):
            claims["role"] = user["role"]

    await ws_manager.connect(websocket, claims)

    # Send initial welcome / connection ack
    try:
        await websocket.send_text(
            json.dumps(
                {
                    "type": "ws:connected",
                    "data": {
                        "message": "Connection established",
                        "authenticated": True,
                        "serverTime": datetime.now(timezone.utc).isoformat(),
                    },
                }
            )
        )
    except Exception:
        pass

    try:
        while True:
            text = await websocket.receive_text()
            try:
                msg = json.loads(text)
            except Exception:
                msg = {"type": "raw", "content": text}

            msg_type = msg.get("type", "")

            if msg_type == "ping":
                if not await _session_alive(websocket, claims):
                    await websocket.close(code=1008, reason="Session ended")
                    break
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": "pong",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        }
                    )
                )

            elif msg_type == "get_stats":
                if (claims.get("role") or "").upper() == "CANDIDATE":
                    continue
                comp_id = str(claims.get("company_id") or "").strip()
                if not comp_id:
                    continue
                app = websocket.app
                db = getattr(app.state, "db", None)
                redis = getattr(app.state, "redis", None)
                if db is not None:
                    from app.services.stats_service import get_stats

                    stats = await get_stats(
                        db,
                        redis,
                        force=True,
                        user_id=str(claims.get("sub") or ""),
                        company_id=comp_id,
                        scope="personal",
                    )
                    await websocket.send_text(
                        json.dumps({"type": "stats:updated", "data": stats})
                    )

            elif msg_type == "generate_insight":
                if (claims.get("role") or "").upper() == "CANDIDATE":
                    await websocket.send_text(
                        json.dumps({"type": "error", "message": "Recruiter access required"})
                    )
                    continue
                comp_id = str(claims.get("company_id") or "").strip()
                if not comp_id:
                    await websocket.send_text(
                        json.dumps({"type": "error", "message": "Company workspace required"})
                    )
                    continue

                app = websocket.app
                db = getattr(app.state, "db", None)
                redis = getattr(app.state, "redis", None)
                if db is not None:
                    from app.services.stats_service import generate_dynamic_insight

                    insight = await generate_dynamic_insight(
                        db, redis, user_id=str(claims.get("sub") or ""), company_id=comp_id
                    )
                    insight["company_id"] = comp_id
                    await ws_manager.broadcast("insight:new", insight)
                    await ws_manager.broadcast(
                        "notification:new",
                        {
                            "id": f"notif-{uuid.uuid4().hex[:6]}",
                            "company_id": comp_id,
                            "title": "AI Pipeline Insight",
                            "message": insight.get("text", "New hiring trend detected."),
                            "time": "just now",
                            "tone": insight.get("tone", "olive"),
                        },
                    )

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        log.warning("ws: error in connection loop: %s", exc)
    finally:
        await ws_manager.disconnect(websocket)
