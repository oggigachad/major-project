"use client";

/* ------------------------------------------------------------------ */
/* One shared live connection per browser tab.                         */
/*                                                                     */
/* Every screen that wants server pushes subscribes here instead of    */
/* opening its own socket. The connection opens with the first         */
/* subscriber, closes shortly after the last one leaves, renews the    */
/* session before reconnecting, and keeps a heartbeat so a signed-out  */
/* or revoked session is noticed.                                      */
/* ------------------------------------------------------------------ */

import { useEffect, useRef, useState } from "react";
import { refreshSession, wsUrl } from "./api-client";

export type LiveStatus = "connecting" | "connected" | "disconnected";
type Listener = (type: string, data: any, timestamp?: string) => void;
type StatusListener = (status: LiveStatus) => void;

const listeners = new Set<Listener>();
const statusListeners = new Set<StatusListener>();
let socket: WebSocket | null = null;
let status: LiveStatus = "disconnected";
let attempts = 0;
let reconnectTimer: number | null = null;
let heartbeat: number | null = null;
let closeTimer: number | null = null;
let wantOpen = false;

function setStatus(next: LiveStatus) {
  status = next;
  statusListeners.forEach((l) => l(next));
}

function clearTimers() {
  if (reconnectTimer) window.clearTimeout(reconnectTimer);
  if (heartbeat) window.clearInterval(heartbeat);
  reconnectTimer = null;
  heartbeat = null;
}

function connect() {
  if (!wantOpen || socket) return;
  const url = wsUrl("/api/v1/ws");
  if (!url) return;
  setStatus("connecting");
  let ws: WebSocket;
  try {
    ws = new WebSocket(url);
  } catch {
    setStatus("disconnected");
    scheduleReconnect();
    return;
  }
  socket = ws;

  ws.onopen = () => {
    attempts = 0;
    setStatus("connected");
    heartbeat = window.setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "ping" }));
    }, 25000);
  };

  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      if (!msg?.type || msg.type === "pong") return;
      listeners.forEach((l) => l(msg.type, msg.data, msg.timestamp));
    } catch {
      /* ignore malformed frames */
    }
  };

  ws.onclose = () => {
    if (heartbeat) window.clearInterval(heartbeat);
    heartbeat = null;
    if (socket === ws) socket = null;
    setStatus("disconnected");
    scheduleReconnect();
  };

  ws.onerror = () => {
    try {
      ws.close();
    } catch {
      /* already closing */
    }
  };
}

function scheduleReconnect() {
  if (!wantOpen || reconnectTimer) return;
  const delay = Math.min(1000 * 2 ** attempts, 15000);
  attempts += 1;
  reconnectTimer = window.setTimeout(async () => {
    reconnectTimer = null;
    // The handshake needs a valid access cookie: renew it first.
    await refreshSession();
    connect();
  }, delay);
}

function open() {
  if (closeTimer) {
    window.clearTimeout(closeTimer);
    closeTimer = null;
  }
  wantOpen = true;
  connect();
}

function closeSoon() {
  if (closeTimer) window.clearTimeout(closeTimer);
  closeTimer = window.setTimeout(() => {
    if (listeners.size > 0 || statusListeners.size > 0) return;
    wantOpen = false;
    clearTimers();
    if (socket) {
      const s = socket;
      socket = null;
      s.onclose = null;
      s.close();
    }
    setStatus("disconnected");
  }, 800);
}

export function subscribeLive(listener: Listener, onStatus?: StatusListener): () => void {
  listeners.add(listener);
  if (onStatus) {
    statusListeners.add(onStatus);
    onStatus(status);
  }
  open();
  return () => {
    listeners.delete(listener);
    if (onStatus) statusListeners.delete(onStatus);
    if (listeners.size === 0 && statusListeners.size === 0) closeSoon();
  };
}

/** Run `handler` for every pushed event while the component is mounted. */
export function useLive(handler: Listener): LiveStatus {
  const ref = useRef(handler);
  const [state, setState] = useState<LiveStatus>(status);
  useEffect(() => {
    ref.current = handler;
  });
  useEffect(() => subscribeLive((t, d, ts) => ref.current(t, d, ts), setState), []);
  return state;
}

/** Ask the server for a refreshed value over the open socket. */
export function sendLive(message: Record<string, unknown>) {
  if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}
