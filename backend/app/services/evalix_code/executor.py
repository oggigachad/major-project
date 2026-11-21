"""Sandboxed Code Execution Engine for technical candidate assessments.

Architecture derived from Judge0 and Leetcode-Clone:
- Multi-language support (Python 3, JavaScript / Node, C, C++, Java)
- Online compiler execution via Judge0 CE API with local sandbox fallback
- Subprocess isolation with strict execution timeout and output cap
- Test case evaluation against expected outputs
- Comprehensive execution status (Accepted, Wrong Answer, Time Limit Exceeded, Runtime Error)
"""

import asyncio
import ast
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.core.config import get_settings

log = logging.getLogger("evalix.code")
EXECUTION_TIMEOUT_SECONDS = get_settings().code_time_limit_seconds

MAX_OUTPUT_BYTES = 64 * 1024  # 64 KB cap

# Judge0 CE Public Language IDs
JUDGE0_LANGUAGE_MAP: Dict[str, int] = {
    "c": 50,           # C (GCC 9.2.0)
    "cpp": 54,         # C++ (GCC 9.2.0)
    "c++": 54,
    "java": 62,        # Java (OpenJDK 13.0.1)
    "python": 71,      # Python (3.8.1)
    "python3": 71,
    "javascript": 63,  # JavaScript (Node.js 12.14.0)
    "js": 63,
    "node": 63,
}


@dataclass
class CodeExecutionResult:
    stdout: str
    stderr: str
    exit_code: int
    execution_time_ms: int
    status: str  # "Accepted", "Runtime Error", "Time Limit Exceeded", "Memory Limit Exceeded"


@dataclass
class TestCaseResult:
    test_case_id: int
    stdin: str
    expected_output: str
    actual_output: str
    passed: bool
    execution_time_ms: int
    error: Optional[str] = None


# Pre-configured technical interview challenges
CHALLENGES: Dict[str, Dict[str, Any]] = {
    "two-sum": {
        "id": "two-sum",
        "title": "Two Sum",
        "difficulty": "Easy",
        "category": "Arrays & Hashing",
        "description": (
            "Given an array of integers `nums` and an integer `target`, return "
            "indices of the two numbers such that they add up to `target`.\n\n"
            "You may assume that each input would have exactly one solution, and you may not use the same element twice.\n"
            "You can return the answer in any order."
        ),
        "starter_code": {
            "python": (
                "def two_sum(nums, target):\n"
                "    # TODO: Implement your solution here\n"
                "    # Return a list of two indices [index1, index2] that add up to target\n"
                "    return []\n\n"
                "import sys, json\n"
                "if __name__ == '__main__':\n"
                "    lines = sys.stdin.read().splitlines()\n"
                "    if lines:\n"
                "        nums = json.loads(lines[0])\n"
                "        target = int(lines[1])\n"
                "        print(json.dumps(two_sum(nums, target)))\n"
            ),
            "javascript": (
                "function twoSum(nums, target) {\n"
                "    // TODO: Implement your solution here\n"
                "    // Return an array of two indices [index1, index2] that add up to target\n"
                "    return [];\n"
                "}\n\n"
                "const fs = require('fs');\n"
                "const input = fs.readFileSync(0, 'utf-8').trim().split('\\n');\n"
                "if (input.length >= 2) {\n"
                "    const nums = JSON.parse(input[0]);\n"
                "    const target = parseInt(input[1], 10);\n"
                "    console.log(JSON.stringify(twoSum(nums, target)));\n"
                "}\n"
            ),
            "cpp": (
                "#include <iostream>\n"
                "#include <vector>\n"
                "#include <string>\n"
                "#include <sstream>\n\n"
                "std::vector<int> twoSum(std::vector<int>& nums, int target) {\n"
                "    // TODO: Implement your solution here\n"
                "    // Return a vector of two indices that add up to target\n"
                "    return {};\n"
                "}\n\n"
                "int main() {\n"
                "    std::string line;\n"
                "    if (!std::getline(std::cin, line)) return 0;\n"
                "    int target;\n"
                "    std::cin >> target;\n"
                "    for (char &c : line) if (c == '[' || c == ']' || c == ',') c = ' ';\n"
                "    std::stringstream ss(line);\n"
                "    std::vector<int> nums;\n"
                "    int val;\n"
                "    while (ss >> val) nums.push_back(val);\n"
                "    std::vector<int> res = twoSum(nums, target);\n"
                "    if (res.size() >= 2) std::cout << \"[\" << res[0] << \", \" << res[1] << \"]\" << std::endl;\n"
                "    else std::cout << \"[]\" << std::endl;\n"
                "    return 0;\n"
                "}\n"
            ),
            "c": (
                "#include <stdio.h>\n"
                "#include <stdlib.h>\n\n"
                "void twoSum(int* nums, int numsSize, int target, int* res) {\n"
                "    // TODO: Implement your solution here\n"
                "    // Store the two indices into res[0] and res[1]\n"
                "    res[0] = -1;\n"
                "    res[1] = -1;\n"
                "}\n\n"
                "int main() {\n"
                "    char line[512];\n"
                "    if (!fgets(line, sizeof(line), stdin)) return 0;\n"
                "    int target;\n"
                "    if (scanf(\"%d\", &target) != 1) return 0;\n"
                "    int nums[256];\n"
                "    int n = 0;\n"
                "    char* p = line;\n"
                "    while (*p) {\n"
                "        while (*p == ' ' || *p == '[' || *p == ']' || *p == ',') p++;\n"
                "        if (*p == '-' || (*p >= '0' && *p <= '9')) {\n"
                "            nums[n++] = (int)strtol(p, &p, 10);\n"
                "        } else { p++; }\n"
                "    }\n"
                "    int res[2] = {-1, -1};\n"
                "    twoSum(nums, n, target, res);\n"
                "    printf(\"[%d, %d]\\n\", res[0], res[1]);\n"
                "    return 0;\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n\n"
                "public class Main {\n"
                "    public static int[] twoSum(int[] nums, int target) {\n"
                "        // TODO: Implement your solution here\n"
                "        // Return an array of two indices that add up to target\n"
                "        return new int[]{};\n"
                "    }\n\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        if (!sc.hasNextLine()) return;\n"
                "        String line = sc.nextLine().replaceAll(\"[\\\\[\\\\],]\", \" \");\n"
                "        if (!sc.hasNextInt()) return;\n"
                "        int target = sc.nextInt();\n"
                "        Scanner lineSc = new Scanner(line);\n"
                "        List<Integer> list = new ArrayList<>();\n"
                "        while (lineSc.hasNextInt()) list.add(lineSc.nextInt());\n"
                "        int[] nums = list.stream().mapToInt(i -> i).toArray();\n"
                "        int[] res = twoSum(nums, target);\n"
                "        System.out.println(Arrays.toString(res));\n"
                "    }\n"
                "}\n"
            ),
        },
        "sample_test_cases": [
            {
                "id": 1,
                "stdin": "[2, 7, 11, 15]\n9",
                "expected_output": "[0, 1]",
            },
            {
                "id": 2,
                "stdin": "[3, 2, 4]\n6",
                "expected_output": "[1, 2]",
            },
            {
                "id": 3,
                "stdin": "[3, 3]\n6",
                "expected_output": "[0, 1]",
            },
        ],
        "hidden_test_cases": [
            {
                "id": 4,
                "stdin": "[1, 5, 8, 12, 14]\n20",
                "expected_output": "[2, 3]",
            },
            {
                "id": 5,
                "stdin": "[-1, -2, -3, -4, -5]\n-8",
                "expected_output": "[2, 4]",
            },
        ],
    },
    "longest-substring": {
        "id": "longest-substring",
        "title": "Longest Substring Without Repeating Characters",
        "difficulty": "Medium",
        "category": "Sliding Window",
        "description": (
            "Given a string `s`, find the length of the longest substring without repeating characters.\n\n"
            "Example 1: Input: s = \"abcabcbb\" -> Output: 3 (The answer is \"abc\", with the length of 3).\n"
            "Example 2: Input: s = \"bbbbb\" -> Output: 1."
        ),
        "starter_code": {
            "python": (
                "def length_of_longest_substring(s: str) -> int:\n"
                "    # TODO: Implement your solution here\n"
                "    return 0\n\n"
                "import sys\n"
                "if __name__ == '__main__':\n"
                "    s = sys.stdin.read().strip()\n"
                "    print(length_of_longest_substring(s))\n"
            ),
            "javascript": (
                "function lengthOfLongestSubstring(s) {\n"
                "    // TODO: Implement your solution here\n"
                "    return 0;\n"
                "}\n\n"
                "const fs = require('fs');\n"
                "const input = fs.readFileSync(0, 'utf-8').trim();\n"
                "console.log(lengthOfLongestSubstring(input));\n"
            ),
            "cpp": (
                "#include <iostream>\n"
                "#include <string>\n\n"
                "int lengthOfLongestSubstring(const std::string& s) {\n"
                "    // TODO: Implement your solution here\n"
                "    return 0;\n"
                "}\n\n"
                "int main() {\n"
                "    std::string s;\n"
                "    std::getline(std::cin, s);\n"
                "    while (!s.empty() && (s.back() == '\\r' || s.back() == '\\n')) s.pop_back();\n"
                "    std::cout << lengthOfLongestSubstring(s) << std::endl;\n"
                "    return 0;\n"
                "}\n"
            ),
            "c": (
                "#include <stdio.h>\n"
                "#include <string.h>\n\n"
                "int lengthOfLongestSubstring(const char* s) {\n"
                "    // TODO: Implement your solution here\n"
                "    return 0;\n"
                "}\n\n"
                "int main() {\n"
                "    char buf[1024] = {0};\n"
                "    if (fgets(buf, sizeof(buf), stdin)) {\n"
                "        size_t l = strlen(buf);\n"
                "        while (l > 0 && (buf[l-1] == '\\n' || buf[l-1] == '\\r')) buf[--l] = '\\0';\n"
                "    }\n"
                "    printf(\"%d\\n\", lengthOfLongestSubstring(buf));\n"
                "    return 0;\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n\n"
                "public class Main {\n"
                "    public static int lengthOfLongestSubstring(String s) {\n"
                "        // TODO: Implement your solution here\n"
                "        return 0;\n"
                "    }\n\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        String s = sc.hasNextLine() ? sc.nextLine().trim() : \"\";\n"
                "        System.out.println(lengthOfLongestSubstring(s));\n"
                "    }\n"
                "}\n"
            ),
        },
        "sample_test_cases": [
            {"id": 1, "stdin": "abcabcbb", "expected_output": "3"},
            {"id": 2, "stdin": "bbbbb", "expected_output": "1"},
            {"id": 3, "stdin": "pwwkew", "expected_output": "3"},
        ],
        "hidden_test_cases": [
            {"id": 4, "stdin": "", "expected_output": "0"},
            {"id": 5, "stdin": "dvdf", "expected_output": "3"},
        ],
    },
    "valid-parentheses": {
        "id": "valid-parentheses",
        "title": "Valid Parentheses",
        "difficulty": "Easy",
        "category": "Stacks & Strings",
        "description": (
            "Given a string `s` containing just the characters '(', ')', '{', '}', '[' and ']', "
            "determine if the input string is valid.\n\n"
            "An input string is valid if open brackets are closed by the same type of brackets, "
            "and open brackets are closed in the correct order.\n\n"
            "Example 1: Input: s = \"()[]{}\" -> Output: true\n"
            "Example 2: Input: s = \"(]\" -> Output: false"
        ),
        "starter_code": {
            "python": (
                "def is_valid(s: str) -> bool:\n"
                "    # TODO: Implement your solution here\n"
                "    return False\n\n"
                "import sys\n"
                "if __name__ == '__main__':\n"
                "    s = sys.stdin.read().strip()\n"
                "    print('true' if is_valid(s) else 'false')\n"
            ),
            "javascript": (
                "function isValid(s) {\n"
                "    // TODO: Implement your solution here\n"
                "    return false;\n"
                "}\n\n"
                "const fs = require('fs');\n"
                "const input = fs.readFileSync(0, 'utf-8').trim();\n"
                "console.log(isValid(input) ? 'true' : 'false');\n"
            ),
            "cpp": (
                "#include <iostream>\n"
                "#include <string>\n\n"
                "bool isValid(const std::string& s) {\n"
                "    // TODO: Implement your solution here\n"
                "    return false;\n"
                "}\n\n"
                "int main() {\n"
                "    std::string s;\n"
                "    std::getline(std::cin, s);\n"
                "    while (!s.empty() && (s.back() == '\\r' || s.back() == '\\n')) s.pop_back();\n"
                "    std::cout << (isValid(s) ? \"true\" : \"false\") << std::endl;\n"
                "    return 0;\n"
                "}\n"
            ),
            "c": (
                "#include <stdio.h>\n"
                "#include <stdbool.h>\n"
                "#include <string.h>\n\n"
                "bool isValid(const char* s) {\n"
                "    // TODO: Implement your solution here\n"
                "    return false;\n"
                "}\n\n"
                "int main() {\n"
                "    char buf[1024] = {0};\n"
                "    if (fgets(buf, sizeof(buf), stdin)) {\n"
                "        size_t l = strlen(buf);\n"
                "        while (l > 0 && (buf[l-1] == '\\n' || buf[l-1] == '\\r')) buf[--l] = '\\0';\n"
                "    }\n"
                "    printf(\"%s\\n\", isValid(buf) ? \"true\" : \"false\");\n"
                "    return 0;\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n\n"
                "public class Main {\n"
                "    public static boolean isValid(String s) {\n"
                "        // TODO: Implement your solution here\n"
                "        return false;\n"
                "    }\n\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        String s = sc.hasNextLine() ? sc.nextLine().trim() : \"\";\n"
                "        System.out.println(isValid(s) ? \"true\" : \"false\");\n"
                "    }\n"
                "}\n"
            ),
        },
        "sample_test_cases": [
            {"id": 1, "stdin": "()[]{}", "expected_output": "true"},
            {"id": 2, "stdin": "(]", "expected_output": "false"},
            {"id": 3, "stdin": "([{}])", "expected_output": "true"},
        ],
        "hidden_test_cases": [
            {"id": 4, "stdin": "{", "expected_output": "false"},
            {"id": 5, "stdin": "", "expected_output": "true"},
        ],
    },
    "palindrome-check": {
        "id": "palindrome-check",
        "title": "Valid Palindrome",
        "difficulty": "Easy",
        "category": "Two Pointers",
        "description": (
            "A phrase is a palindrome if, after converting all uppercase letters into lowercase letters "
            "and removing all non-alphanumeric characters, it reads the same forward and backward.\n\n"
            "Example: Input: s = \"A man, a plan, a canal: Panama\" -> Output: true"
        ),
        "starter_code": {
            "python": (
                "def is_palindrome(s: str) -> bool:\n"
                "    # TODO: Implement your solution here\n"
                "    return False\n\n"
                "import sys\n"
                "if __name__ == '__main__':\n"
                "    s = sys.stdin.read().strip()\n"
                "    print('true' if is_palindrome(s) else 'false')\n"
            ),
            "javascript": (
                "function isPalindrome(s) {\n"
                "    // TODO: Implement your solution here\n"
                "    return false;\n"
                "}\n\n"
                "const fs = require('fs');\n"
                "const input = fs.readFileSync(0, 'utf-8').trim();\n"
                "console.log(isPalindrome(input) ? 'true' : 'false');\n"
            ),
            "cpp": (
                "#include <iostream>\n"
                "#include <string>\n\n"
                "bool isPalindrome(const std::string& s) {\n"
                "    // TODO: Implement your solution here\n"
                "    return false;\n"
                "}\n\n"
                "int main() {\n"
                "    std::string s;\n"
                "    std::getline(std::cin, s);\n"
                "    while (!s.empty() && (s.back() == '\\r' || s.back() == '\\n')) s.pop_back();\n"
                "    std::cout << (isPalindrome(s) ? \"true\" : \"false\") << std::endl;\n"
                "    return 0;\n"
                "}\n"
            ),
            "c": (
                "#include <stdio.h>\n"
                "#include <stdbool.h>\n"
                "#include <string.h>\n\n"
                "bool isPalindrome(const char* s) {\n"
                "    // TODO: Implement your solution here\n"
                "    return false;\n"
                "}\n\n"
                "int main() {\n"
                "    char buf[1024] = {0};\n"
                "    if (fgets(buf, sizeof(buf), stdin)) {\n"
                "        size_t l = strlen(buf);\n"
                "        while (l > 0 && (buf[l-1] == '\\n' || buf[l-1] == '\\r')) buf[--l] = '\\0';\n"
                "    }\n"
                "    printf(\"%s\\n\", isPalindrome(buf) ? \"true\" : \"false\");\n"
                "    return 0;\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n\n"
                "public class Main {\n"
                "    public static boolean isPalindrome(String s) {\n"
                "        // TODO: Implement your solution here\n"
                "        return false;\n"
                "    }\n\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        String s = sc.hasNextLine() ? sc.nextLine().trim() : \"\";\n"
                "        System.out.println(isPalindrome(s) ? \"true\" : \"false\");\n"
                "    }\n"
                "}\n"
            ),
        },
        "sample_test_cases": [
            {"id": 1, "stdin": "A man, a plan, a canal: Panama", "expected_output": "true"},
            {"id": 2, "stdin": "race a car", "expected_output": "false"},
        ],
        "hidden_test_cases": [
            {"id": 3, "stdin": " ", "expected_output": "true"},
            {"id": 4, "stdin": "0P", "expected_output": "false"},
        ],
    },
}


# Dangerous patterns blocked from untrusted execution
BLOCKED_PATTERNS_PYTHON = [
    r"\bimport\s+os\b",
    r"\bfrom\s+os\b",
    r"\bimport\s+subprocess\b",
    r"\bfrom\s+subprocess\b",
    r"\bimport\s+socket\b",
    r"\bfrom\s+socket\b",
    r"\bimport\s+shutil\b",
    r"\bfrom\s+shutil\b",
    r"\bimport\s+pty\b",
    r"\bimport\s+importlib\b",
    r"\bfrom\s+importlib\b",
    r"\bimport\s+ctypes\b",
    r"\bfrom\s+ctypes\b",
    r"\bpathlib\b",
    r"\bsys\.modules\b",
    r"\b__builtins__\b",
    r"\b__import__\b",
    r"\b__subclasses__\b",
    r"\bbuiltins\b",
    r"\bbreakpoint\b",
    r"\bcompile\s*\(",
    r"\beval\s*\(",
    r"\bexec\s*\(",
    r"\bopen\s*\(",
    r"\bgetattr\b",
    r"\bglobals\s*\(",
    r"\bvars\s*\(",
    r"\bimport\s+urllib\b",
    r"\bfrom\s+urllib\b",
    r"\bimport\s+requests\b",
    r"\bfrom\s+requests\b",
    r"\bimport\s+httpx\b",
    r"\bfrom\s+httpx\b",
    r"\bimport\s+io\b",
    r"\bfrom\s+io\b",
    r"\bimport\s+linecache\b",
    r"\bimport\s+posix\b",
    r"\bimport\s+nt\b",
]

BLOCKED_PATTERNS_JS = [
    r"\bfs\b",
    r"\bfs/promises\b",
    r"\bchild_process\b",
    r"\bcluster\b",
    r"\bnet\b",
    r"\bdgram\b",
    r"\bvm\b",
    r"\bworker_threads\b",
    r"\bhttp\b",
    r"\bhttps\b",
    r"\bws\b",
    r"\bglobal\b",
    r"\bprocess\.binding\b",
    r"\bprocess\.mainModule\b",
    r"\bprocess\.exit\b",
    r"\bprocess\.kill\b",
    r"\bprocess\.env\b",
    r"\beval\s*\(",
    r"\bFunction\s*\(",
    r"\bimport\s*\(",
    r"\brequire\s*\(\s*['\"]fs",
]

BLOCKED_PATTERNS_CPP = [
    r"\bsystem\s*\(",
    r"\bfork\s*\(",
    r"\bexec[lvp]*\s*\(",
    r"\bkill\s*\(",
    r"\bpopen\s*\(",
    r"\bsocket\s*\(",
]

BLOCKED_PATTERNS_JAVA = [
    r"Runtime\.getRuntime\(\)",
    r"ProcessBuilder",
    r"System\.exit",
    r"java\.net\.",
    r"java\.lang\.reflect",
]


def _check_code_safety(source_code: str, language: str) -> Optional[str]:
    """Scan code for dangerous calls before executing."""
    import re

    lang = language.lower()
    if lang in ("python", "python3", "py"):
        patterns = BLOCKED_PATTERNS_PYTHON
    elif lang in ("javascript", "js", "node"):
        patterns = BLOCKED_PATTERNS_JS
    elif lang in ("c", "cpp", "c++"):
        patterns = BLOCKED_PATTERNS_CPP
    elif lang in ("java",):
        patterns = BLOCKED_PATTERNS_JAVA
    else:
        patterns = []

    for pat in patterns:
        if re.search(pat, source_code, re.IGNORECASE):
            return f"Security Restriction: Blocked dangerous symbol/call matching pattern '{pat}'."
    return None


def _run_subprocess_sync(cmd: List[str], stdin_str: str, timeout: float, cwd: Optional[str] = None) -> CodeExecutionResult:
    """Execute command in sandboxed subprocess with timeout and clean environment."""
    start_time = time.monotonic()

    # Scrub ambient environment to prevent leaking secrets/credentials to untrusted candidate code
    safe_env = {
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        "PYTHONIOENCODING": "utf-8",
        "NODE_ENV": "production",
    }

    try:
        proc = subprocess.run(
            cmd,
            input=stdin_str,
            text=True,
            capture_output=True,
            timeout=timeout,
            cwd=cwd,
            env=safe_env,
        )
        elapsed_ms = int((time.monotonic() - start_time) * 1000)
        stdout = proc.stdout[:MAX_OUTPUT_BYTES]
        stderr = proc.stderr[:MAX_OUTPUT_BYTES]

        status = "Accepted" if proc.returncode == 0 else "Runtime Error"
        return CodeExecutionResult(
            stdout=stdout,
            stderr=stderr,
            exit_code=proc.returncode,
            execution_time_ms=elapsed_ms,
            status=status,
        )
    except subprocess.TimeoutExpired:
        elapsed_ms = int((time.monotonic() - start_time) * 1000)
        return CodeExecutionResult(
            stdout="",
            stderr=f"Time Limit Exceeded ({timeout}s)",
            exit_code=-1,
            execution_time_ms=elapsed_ms,
            status="Time Limit Exceeded",
        )
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start_time) * 1000)
        return CodeExecutionResult(
            stdout="",
            stderr=str(exc),
            exit_code=-1,
            execution_time_ms=elapsed_ms,
            status="Runtime Error",
        )


async def execute_online_compiler(source_code: str, language: str, stdin_data: str = "") -> CodeExecutionResult:
    """Execute code via online sandboxed compiler API (Judge0 CE)."""
    lang_lower = language.lower()
    lang_id = JUDGE0_LANGUAGE_MAP.get(lang_lower, 54)

    payload = {
        "source_code": source_code,
        "language_id": lang_id,
        "stdin": stdin_data,
    }

    cfg = get_settings()
    if not cfg.judge0_url:
        return CodeExecutionResult(
            stdout="",
            stderr="Compiled languages are not enabled on this server. Choose Python or JavaScript.",
            exit_code=1,
            execution_time_ms=0,
            status="Runtime Error",
        )
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "EvalixAI"}
    if cfg.judge0_api_key:
        headers["X-Auth-Token"] = cfg.judge0_api_key

    def _call_judge0():
        req = urllib.request.Request(
            f"{cfg.judge0_url.rstrip('/')}/submissions?wait=true",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=14) as resp:
            return json.loads(resp.read().decode("utf-8"))

    loop = asyncio.get_running_loop()
    try:
        data = await loop.run_in_executor(None, _call_judge0)
        stdout = data.get("stdout") or ""
        stderr = data.get("stderr") or data.get("compile_output") or ""
        status_info = data.get("status") or {}
        status_id = status_info.get("id", 3)
        time_s = float(data.get("time") or 0.0)
        time_ms = int(time_s * 1000)

        # Status ID 3: Accepted, 5: Time Limit Exceeded, 6: Compilation Error
        exit_code = 0 if status_id == 3 else 1
        final_status = "Accepted" if status_id == 3 else ("Time Limit Exceeded" if status_id == 5 else "Runtime Error")

        return CodeExecutionResult(
            stdout=stdout[:MAX_OUTPUT_BYTES],
            stderr=stderr[:MAX_OUTPUT_BYTES],
            exit_code=exit_code,
            execution_time_ms=time_ms,
            status=final_status,
        )
    except Exception as exc:
        log.warning("Online compiler execution failed: %s", exc)
        return CodeExecutionResult(
            stdout="",
            stderr=f"Online compiler compilation/runtime error: {str(exc)}",
            exit_code=1,
            execution_time_ms=0,
            status="Runtime Error",
        )


async def execute_code(source_code: str, language: str, stdin_data: str = "") -> CodeExecutionResult:
    """Run source code asynchronously across supported languages with safety filters."""
    lang = language.lower()

    # Static security check
    violation = _check_code_safety(source_code, lang)
    if violation:
        return CodeExecutionResult(
            stdout="",
            stderr=violation,
            exit_code=1,
            execution_time_ms=0,
            status="Runtime Error",
        )

    # C, C++, and Java: Online Sandboxed Compiler (Judge0 CE)
    if lang in ("c", "cpp", "c++", "java"):
        return await execute_online_compiler(source_code, lang, stdin_data)

    elif lang in ("python", "python3", "py"):
        temp_dir = tempfile.mkdtemp(prefix="evalix_sandbox_")
        temp_path = os.path.join(temp_dir, "solution.py")
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(source_code)

        try:
            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(
                None,
                _run_subprocess_sync,
                [sys.executable, "-I", temp_path],  # -I isolates Python from user site/env
                stdin_data,
                EXECUTION_TIMEOUT_SECONDS,
                temp_dir,
            )
            return result
        finally:
            try:
                import shutil
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception:
                pass
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except Exception:
                    pass

    elif lang in ("javascript", "js", "node"):
        temp_dir = tempfile.mkdtemp(prefix="evalix_sandbox_js_")
        temp_path = os.path.join(temp_dir, "solution.js")
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(source_code)

        try:
            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(
                None,
                _run_subprocess_sync,
                ["node", "--no-addons", "--disallow-code-generation-from-strings", temp_path],
                stdin_data,
                EXECUTION_TIMEOUT_SECONDS,
                temp_dir,
            )
            return result
        finally:
            try:
                import shutil
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception:
                pass

    else:
        # Fallback to online compiler for any other supported language
        if lang in JUDGE0_LANGUAGE_MAP:
            return await execute_online_compiler(source_code, lang, stdin_data)
        return CodeExecutionResult(
            stdout="",
            stderr=f"Unsupported execution environment: {language}",
            exit_code=1,
            execution_time_ms=0,
            status="Runtime Error",
        )


def analyze_code_metrics(source_code: str, language: str = "python") -> Dict[str, Any]:
    """Calculate static AST code complexity and structural similarity signature (FR-4.6, FR-4.7)."""
    lines = source_code.splitlines()
    loc = len(lines)
    non_empty_loc = len([l for l in lines if l.strip() and not l.strip().startswith(("#", "//", "/*", "*"))])

    complexity = 1
    func_count = 0
    class_count = 0
    max_depth = 0
    node_types: List[str] = []

    clean_lang = (language or "python").lower()
    if clean_lang in ("python", "python3"):
        try:
            tree = ast.parse(source_code)
            for node in ast.walk(tree):
                node_types.append(type(node).__name__)
                if isinstance(node, (ast.If, ast.While, ast.For, ast.AsyncFor, ast.ExceptHandler, ast.With, ast.AsyncWith)):
                    complexity += 1
                elif isinstance(node, ast.BoolOp):
                    complexity += len(node.values) - 1
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    func_count += 1
                elif isinstance(node, ast.ClassDef):
                    class_count += 1

            def get_depth(node, current_depth=0):
                nonlocal max_depth
                max_depth = max(max_depth, current_depth)
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, (ast.If, ast.While, ast.For, ast.FunctionDef, ast.ClassDef)):
                        get_depth(child, current_depth + 1)
                    else:
                        get_depth(child, current_depth)

            get_depth(tree)
        except Exception:
            branch_tokens = re.findall(r"\b(if|elif|while|for|except|and|or)\b", source_code)
            complexity = 1 + len(branch_tokens)
            func_count = len(re.findall(r"\bdef\s+\w+", source_code))
            class_count = len(re.findall(r"\bclass\s+\w+", source_code))
    else:
        branch_tokens = re.findall(r"\b(if|else\s+if|while|for|switch|case|catch|&&|\|\|)\b", source_code)
        complexity = 1 + len(branch_tokens)
        func_count = len(re.findall(r"\b(function\s+\w+|\w+\s*\([^)]*\)\s*\{)", source_code))
        class_count = len(re.findall(r"\bclass\s+\w+", source_code))
        max_depth = max(1, source_code.count("{") - source_code.count("}")) if "{" in source_code else 1
        node_types = branch_tokens

    struct_str = ",".join(node_types[:200])
    structural_hash = hashlib.sha256(struct_str.encode()).hexdigest()[:16] if struct_str else "0000000000000000"
    rating = "Simple" if complexity <= 5 else "Moderate" if complexity <= 10 else "Complex"

    return {
        "loc": loc,
        "non_empty_loc": non_empty_loc,
        "cyclomatic_complexity": complexity,
        "complexity_rating": rating,
        "function_count": func_count,
        "class_count": class_count,
        "max_nesting_depth": max_depth,
        "structural_ast_hash": structural_hash,
    }


async def run_test_cases(
    source_code: str,
    language: str,
    test_cases: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Run code against multiple test cases and calculate pass rate."""
    results: List[TestCaseResult] = []
    total_time_ms = 0
    passed_count = 0

    for idx, tc in enumerate(test_cases, 1):
        stdin_str = str(tc.get("stdin", ""))
        expected = str(tc.get("expected_output", "")).strip()

        exec_res = await execute_code(source_code, language, stdin_str)
        actual = exec_res.stdout.strip()
        total_time_ms += exec_res.execution_time_ms

        # Normalize comparison (e.g. JSON arrays or string whitespace or boolean)
        is_passed = False
        if exec_res.exit_code == 0:
            if actual == expected:
                is_passed = True
            elif actual.lower() == expected.lower():
                is_passed = True
            else:
                try:
                    is_passed = json.loads(actual) == json.loads(expected)
                except Exception:
                    # Strip brackets and whitespace comparison
                    norm_actual = actual.replace(" ", "").replace("[", "").replace("]", "")
                    norm_expected = expected.replace(" ", "").replace("[", "").replace("]", "")
                    is_passed = norm_actual == norm_expected

        if is_passed:
            passed_count += 1

        results.append(
            TestCaseResult(
                test_case_id=tc.get("id", idx),
                stdin=stdin_str,
                expected_output=expected,
                actual_output=actual,
                passed=is_passed,
                execution_time_ms=exec_res.execution_time_ms,
                error=exec_res.stderr if exec_res.stderr else None,
            )
        )

    all_passed = passed_count == len(test_cases)
    pass_percentage = round((passed_count / max(1, len(test_cases))) * 100)

    return {
        "all_passed": all_passed,
        "passed_count": passed_count,
        "total_test_cases": len(test_cases),
        "pass_percentage": pass_percentage,
        "total_time_ms": total_time_ms,
        "metrics": analyze_code_metrics(source_code, language),
        "results": [
            {
                "test_case_id": r.test_case_id,
                "stdin": r.stdin,
                "expected_output": r.expected_output,
                "actual_output": r.actual_output,
                "passed": r.passed,
                "execution_time_ms": r.execution_time_ms,
                "error": r.error,
            }
            for r in results
        ],
    }
