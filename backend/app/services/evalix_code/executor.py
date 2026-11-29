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


# Allowed standard library modules for Python coding assessments
ALLOWED_PYTHON_MODULES = {
    "math",
    "collections",
    "heapq",
    "bisect",
    "itertools",
    "functools",
    "operator",
    "re",
    "json",
    "string",
    "typing",
    "dataclasses",
    "decimal",
    "fractions",
    "random",
    "statistics",
    "datetime",
    "time",
    "copy",
    "enum",
    "abc",
    "queue",
    "array",
    "cmath",
    "sys",
    "hashlib",
    "base64",
    "struct",
    "numbers",
    "types",
    "contextlib",
    "pprint",
}

ALLOWED_SYS_ATTRS = {
    "stdin",
    "stdout",
    "stderr",
    "maxsize",
    "setrecursionlimit",
    "getrecursionlimit",
    "version_info",
    "exit",
    "argv",
}

FORBIDDEN_PYTHON_BUILTINS = {
    "open",
    "eval",
    "exec",
    "compile",
    "__import__",
    "getattr",
    "setattr",
    "delattr",
    "globals",
    "locals",
    "vars",
    "breakpoint",
    "memoryview",
}

ALLOWED_DUNDER_ATTRS = {
    "__init__",
    "__len__",
    "__str__",
    "__repr__",
    "__eq__",
    "__ne__",
    "__lt__",
    "__le__",
    "__gt__",
    "__ge__",
    "__hash__",
    "__iter__",
    "__next__",
    "__getitem__",
    "__setitem__",
    "__delitem__",
    "__contains__",
    "__call__",
    "__enter__",
    "__exit__",
    "__add__",
    "__sub__",
    "__mul__",
    "__truediv__",
    "__floordiv__",
    "__mod__",
    "__pow__",
    "__neg__",
    "__pos__",
    "__abs__",
    "__bool__",
    "__name__",
    "__main__",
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
    r"\bpymongo\b",
    r"\bmotor\b",
    r"\bredis\b",
]

BLOCKED_PATTERNS_JS = [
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
    r"\bprocess\.binding\b",
    r"\bprocess\.dlopen\b",
    r"\bprocess\.mainModule\b",
    r"\bprocess\.exit\b",
    r"\bprocess\.kill\b",
    r"\bprocess\.env\b",
    r"\beval\s*\(",
    r"\bFunction\s*\(",
    r"\bimport\s*\(",
    r"\bfs\s*\.\s*(?!readFileSync\s*\(\s*(?:0|['\"]/dev/stdin['\"])\b)\w+",
    r"\b(?:writeFileSync|readdirSync|unlinkSync|rmdirSync|mkdirSync|openSync|statSync|lstatSync|realpathSync|createReadStream|createWriteStream)\b",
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


def _check_python_ast_safety(source_code: str) -> Optional[str]:
    """Deep AST inspection of Python code: enforces module whitelist on all imports (including comma imports),
    blocks dangerous builtins, dunder escapes, and unauthorized sys attributes."""
    try:
        tree = ast.parse(source_code)
    except SyntaxError:
        return None  # Let the compiler report standard syntax errors

    sys_aliases: set[str] = {"sys"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = (alias.name or "").split(".")[0].strip()
                if root_mod not in ALLOWED_PYTHON_MODULES:
                    return f"Security Restriction: Importing module '{alias.name}' is not allowed in the sandbox."
                if root_mod == "sys" and alias.asname:
                    sys_aliases.add(alias.asname)
        elif isinstance(node, ast.ImportFrom):
            root_mod = (node.module or "").split(".")[0].strip()
            if not root_mod or root_mod not in ALLOWED_PYTHON_MODULES:
                return f"Security Restriction: Importing from module '{node.module}' is not allowed in the sandbox."
            if root_mod == "sys":
                for alias in node.names:
                    if alias.name not in ALLOWED_SYS_ATTRS:
                        return f"Security Restriction: Accessing 'sys.{alias.name}' is not allowed in the sandbox."
        elif isinstance(node, ast.Attribute):
            attr = node.attr or ""
            if attr.startswith("__") and attr.endswith("__") and attr not in ALLOWED_DUNDER_ATTRS:
                return f"Security Restriction: Accessing internal attribute '{attr}' is not allowed."
            if isinstance(node.value, ast.Name) and node.value.id in sys_aliases:
                if attr not in ALLOWED_SYS_ATTRS:
                    return f"Security Restriction: Accessing 'sys.{attr}' is not allowed in the sandbox."
        elif isinstance(node, ast.Name):
            if node.id in ("__builtins__", "__import__", "__loader__", "__spec__", "__subclasses__"):
                return f"Security Restriction: Symbol '{node.id}' is not allowed in the sandbox."
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_PYTHON_BUILTINS:
                return f"Security Restriction: Calling '{node.func.id}()' is not allowed in the sandbox."
    return None


def _check_code_safety(source_code: str, language: str) -> Optional[str]:
    """Scan code for dangerous calls before executing."""
    lang = language.lower()
    if lang in ("python", "python3", "py"):
        ast_err = _check_python_ast_safety(source_code)
        if ast_err:
            return ast_err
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


_PYTHON_SANDBOX_WRAPPER = r'''import builtins
import os
import sys

mem_mb = int(sys.argv[2]) if len(sys.argv) > 2 else 256
target_script = sys.argv[1]
mem_bytes = mem_mb * 1024 * 1024

# 1. Read candidate source code before locking down file opens
with open(target_script, "r", encoding="utf-8") as _f:
    _candidate_source = _f.read()

# 2. Scrub environment variables completely
os.environ.clear()

# 3. Apply OS-level memory, CPU, file size, and process limits
try:
    import resource
    try:
        resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
    except Exception:
        pass
    try:
        resource.setrlimit(resource.RLIMIT_DATA, (mem_bytes, mem_bytes))
    except Exception:
        pass
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    except Exception:
        pass
    try:
        resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024, 1024 * 1024))
    except Exception:
        pass
    try:
        resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    except Exception:
        pass
except ImportError:
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            kernel32 = ctypes.windll.kernel32

            class IO_COUNTERS(ctypes.Structure):
                _fields_ = [(f"f{i}", ctypes.c_ulonglong) for i in range(6)]

            class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("PerProcessUserTimeLimit", ctypes.c_longlong),
                    ("PerJobUserTimeLimit", ctypes.c_longlong),
                    ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD),
                ]

            class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                    ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t),
                ]

            kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
            kernel32.CreateJobObjectW.restype = wintypes.HANDLE
            kernel32.GetCurrentProcess.argtypes = []
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
            kernel32.SetInformationJobObject.restype = wintypes.BOOL
            kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
            kernel32.AssignProcessToJobObject.restype = wintypes.BOOL

            job = kernel32.CreateJobObjectW(None, None)
            if job:
                info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
                # JOB_OBJECT_LIMIT_PROCESS_MEMORY (0x100) | JOB_OBJECT_LIMIT_JOB_MEMORY (0x200) | JOB_OBJECT_LIMIT_ACTIVE_PROCESS (0x8)
                info.BasicLimitInformation.LimitFlags = 0x100 | 0x200 | 0x8
                info.BasicLimitInformation.ActiveProcessLimit = 1
                info.ProcessMemoryLimit = mem_bytes
                info.JobMemoryLimit = mem_bytes
                kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
                kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess())
        except Exception:
            pass

import tracemalloc as _tracemalloc
_tracemalloc.start()

# 4. Pre-import allowed modules and lock down builtins & audit hook
_ALLOWED_MODULES = {
    "math", "collections", "heapq", "bisect", "itertools", "functools",
    "operator", "re", "json", "string", "typing", "dataclasses", "decimal",
    "fractions", "random", "statistics", "datetime", "time", "copy", "enum",
    "abc", "queue", "array", "cmath", "sys", "hashlib", "base64", "struct",
    "numbers", "types", "contextlib", "pprint", "_collections_abc",
}
for _m in list(_ALLOWED_MODULES):
    try:
        __import__(_m)
    except Exception:
        pass

_compiled_code = compile(_candidate_source, "solution.py", "exec")
_orig_import = builtins.__import__
_orig_exec = builtins.exec

def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    root = (name or "").split(".")[0]
    if root not in _ALLOWED_MODULES and name not in sys.modules:
        raise PermissionError(f"Security Restriction: Import of '{name}' is blocked in the sandbox.")
    return _orig_import(name, globals, locals, fromlist, level)

builtins.__import__ = _safe_import
for _b in ("open", "eval", "exec", "compile", "breakpoint"):
    if hasattr(builtins, _b):
        delattr(builtins, _b)

sys.argv = ["solution.py"]

_BLOCKED_AUDIT_PREFIXES = (
    "open",
    "os.",
    "posix.",
    "nt.",
    "subprocess.",
    "socket.",
    "urllib.",
    "http.",
    "ftplib.",
    "smtplib.",
    "telnetlib.",
    "ctypes.",
    "shutil.",
    "glob.",
    "tempfile.",
    "pathlib.",
    "sqlite3.",
    "sys._getframe",
    "builtins.breakpoint",
)

def _audit_guard(event, args):
    if event.startswith(_BLOCKED_AUDIT_PREFIXES):
        raise PermissionError(f"Security Restriction: Operation '{event}' is forbidden in the sandbox.")
    if event == "import":
        mod = (args[0] if args else "") or ""
        root = str(mod).split(".")[0]
        if root not in _ALLOWED_MODULES and str(mod) not in sys.modules:
            raise PermissionError(f"Security Restriction: Import of '{mod}' is forbidden in the sandbox.")

sys.addaudithook(_audit_guard)

_globals = {"__name__": "__main__", "__builtins__": builtins}
_orig_exec(_compiled_code, _globals)
_cur_mem, _peak_mem = _tracemalloc.get_traced_memory()
if _peak_mem > mem_bytes:
    raise MemoryError(f"Security Restriction: Memory limit exceeded ({_peak_mem // (1024 * 1024)} MB > {mem_limit_mb} MB).")
'''

_JS_SANDBOX_RUNNER = r'''"use strict";
const fs = require("fs");
const vm = require("vm");
const origReadFileSync = fs.readFileSync.bind(fs);
const candidatePath = process.argv[2];
const candidateCode = origReadFileSync(candidatePath, "utf-8");

const blocked = () => {
  throw new Error("Security Restriction: File system access is disabled in the sandbox.");
};
for (const key of Object.keys(fs)) {
  try {
    fs[key] = blocked;
  } catch (_) {}
}
fs.readFileSync = function (fd, options) {
  if (fd === 0 || fd === "/dev/stdin") {
    return origReadFileSync(0, options !== undefined ? options : "utf-8");
  }
  throw new Error("Security Restriction: Only reading from stdin (fd 0) is permitted.");
};
if (fs.promises) {
  for (const key of Object.keys(fs.promises)) {
    try {
      fs.promises[key] = async () => blocked();
    } catch (_) {}
  }
}
const ALLOWED_MODULES = new Set(["fs", "node:fs", "path", "node:path", "util", "node:util", "crypto", "node:crypto", "url", "node:url", "querystring", "node:querystring", "buffer", "node:buffer", "assert", "node:assert", "events", "node:events", "stream", "node:stream", "string_decoder", "node:string_decoder"]);
globalThis.require = function (mod) {
  if (!ALLOWED_MODULES.has(String(mod))) {
    throw new Error(`Security Restriction: Import of '${mod}' is disabled in the sandbox.`);
  }
  return require(mod);
};
process.env = {};
process.argv = ["node", "solution.js"];
const script = new vm.Script(candidateCode, { filename: "solution.js" });
script.runInThisContext();
'''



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
    cfg = get_settings()

    payload = {
        "source_code": source_code,
        "language_id": lang_id,
        "stdin": stdin_data,
        "cpu_time_limit": cfg.code_time_limit_seconds,
        "wall_time_limit": max(3.0, cfg.code_time_limit_seconds * 2.5),
        "memory_limit": cfg.code_memory_limit_mb * 1024,  # Judge0 expects KB
        "enable_network": False,
        "max_processes_and_or_threads": 16,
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
    """Run source code asynchronously across supported languages with safety filters and resource limits."""
    lang = language.lower()
    cfg = get_settings()

    # Static & AST security check
    violation = _check_code_safety(source_code, lang)
    if violation:
        return CodeExecutionResult(
            stdout="",
            stderr=violation,
            exit_code=1,
            execution_time_ms=0,
            status="Runtime Error",
        )

    # Route all languages through Judge0 when JUDGE0_URL is configured and code_runner is judge0
    if cfg.judge0_url and (cfg.code_runner.lower() == "judge0" or lang in ("c", "cpp", "c++", "java")):
        return await execute_online_compiler(source_code, lang, stdin_data)

    # C, C++, and Java require Judge0
    if lang in ("c", "cpp", "c++", "java"):
        return await execute_online_compiler(source_code, lang, stdin_data)

    elif lang in ("python", "python3", "py"):
        temp_dir = tempfile.mkdtemp(prefix="evalix_sandbox_")
        temp_path = os.path.join(temp_dir, "solution.py")
        wrapper_path = os.path.join(temp_dir, "_runner.py")
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(source_code)
        with open(wrapper_path, "w", encoding="utf-8") as wf:
            wf.write(_PYTHON_SANDBOX_WRAPPER)

        mem_mb = int(getattr(cfg, "code_memory_limit_mb", 256) or 256)
        timeout_s = float(getattr(cfg, "code_time_limit_seconds", EXECUTION_TIMEOUT_SECONDS) or EXECUTION_TIMEOUT_SECONDS)

        try:
            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(
                None,
                _run_subprocess_sync,
                [sys.executable, "-I", "-S", wrapper_path, temp_path, str(mem_mb)],
                stdin_data,
                timeout_s,
                temp_dir,
            )
            return result
        finally:
            try:
                import shutil
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception:
                pass

    elif lang in ("javascript", "js", "node"):
        temp_dir = tempfile.mkdtemp(prefix="evalix_sandbox_js_")
        temp_path = os.path.join(temp_dir, "solution.js")
        runner_path = os.path.join(temp_dir, "_runner.js")
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(source_code)
        with open(runner_path, "w", encoding="utf-8") as pf:
            pf.write(_JS_SANDBOX_RUNNER)

        mem_mb = int(getattr(cfg, "code_memory_limit_mb", 256) or 256)
        timeout_s = float(getattr(cfg, "code_time_limit_seconds", EXECUTION_TIMEOUT_SECONDS) or EXECUTION_TIMEOUT_SECONDS)

        try:
            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(
                None,
                _run_subprocess_sync,
                [
                    "node",
                    "--no-addons",
                    f"--max-old-space-size={mem_mb}",
                    runner_path,
                    temp_path,
                ],
                stdin_data,
                timeout_s,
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


def compute_code_fingerprints(source_code: str, language: str = "python") -> set[str]:
    """Generate winnowed k-gram fingerprints of normalized code tokens for plagiarism detection (FR-4.4)."""
    # Strip comments and normalize identifiers/literals to structural tokens
    cleaned = re.sub(r"#[^\n]*", "", source_code)
    cleaned = re.sub(r"//[^\n]*", "", cleaned)
    cleaned = re.sub(r"/\*[\s\S]*?\*/", "", cleaned)
    raw_tokens = re.findall(r"[A-Za-z_]\w*|\d+|[^\s\w]", cleaned)
    KEYWORDS = {
        "def", "return", "if", "elif", "else", "for", "while", "in", "range", "len",
        "import", "from", "class", "try", "except", "finally", "with", "as", "True",
        "False", "None", "and", "or", "not", "function", "const", "let", "var",
        "int", "void", "public", "static", "new", "switch", "case", "break", "continue",
    }
    norm_tokens: List[str] = []
    for t in raw_tokens:
        if t in KEYWORDS or not re.match(r"^\w+$", t):
            norm_tokens.append(t)
        elif t.isdigit():
            norm_tokens.append("NUM")
        else:
            norm_tokens.append("ID")

    if len(norm_tokens) < 4:
        return {hashlib.sha256(" ".join(norm_tokens).encode()).hexdigest()[:12]} if norm_tokens else set()

    k = 4
    shingles = [
        hashlib.sha256(" ".join(norm_tokens[i : i + k]).encode()).hexdigest()[:12]
        for i in range(len(norm_tokens) - k + 1)
    ]
    return set(shingles)


def compare_code_similarity(code_a: str, code_b: str, language: str = "python") -> float:
    """Return similarity score in [0.0, 1.0] between two code submissions (FR-4.4)."""
    if not code_a or not code_b:
        return 0.0
    norm_a = re.sub(r"\s+", "", code_a)
    norm_b = re.sub(r"\s+", "", code_b)
    if norm_a and norm_a == norm_b:
        return 1.0
    fp_a = compute_code_fingerprints(code_a, language)
    fp_b = compute_code_fingerprints(code_b, language)
    if not fp_a or not fp_b:
        return 0.0
    union = len(fp_a | fp_b)
    return round(len(fp_a & fp_b) / union, 4) if union else 0.0


def analyze_code_metrics(source_code: str, language: str = "python") -> Dict[str, Any]:
    """Calculate static AST code complexity, Big-O time/space complexity estimate, style score,
    and AI/heuristic code review (FR-4.3, FR-4.4, FR-4.6)."""
    lines = source_code.splitlines()
    loc = len(lines)
    non_empty_loc = len([l for l in lines if l.strip() and not l.strip().startswith(("#", "//", "/*", "*"))])

    complexity = 1
    func_count = 0
    class_count = 0
    max_depth = 0
    max_loop_depth = 0
    has_sorting = bool(re.search(r"\b(sort|sorted|heapq|heappush|heappop)\b", source_code))
    node_types: List[str] = []

    clean_lang = (language or "python").lower()
    if clean_lang in ("python", "python3", "py"):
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

            def get_depth(node, current_depth=0, loop_depth=0):
                nonlocal max_depth, max_loop_depth
                max_depth = max(max_depth, current_depth)
                max_loop_depth = max(max_loop_depth, loop_depth)
                for child in ast.iter_child_nodes(node):
                    is_loop = isinstance(child, (ast.For, ast.AsyncFor, ast.While, ast.ListComp, ast.SetComp, ast.DictComp))
                    is_block = is_loop or isinstance(child, (ast.If, ast.FunctionDef, ast.ClassDef))
                    get_depth(
                        child,
                        current_depth + (1 if is_block else 0),
                        loop_depth + (1 if is_loop else 0),
                    )

            get_depth(tree)
        except Exception:
            branch_tokens = re.findall(r"\b(if|elif|while|for|except|and|or)\b", source_code)
            complexity = 1 + len(branch_tokens)
            func_count = len(re.findall(r"\bdef\s+\w+", source_code))
            class_count = len(re.findall(r"\bclass\s+\w+", source_code))
            max_loop_depth = min(3, len(re.findall(r"\b(for|while)\b", source_code)))
    else:
        branch_tokens = re.findall(r"\b(if|else\s+if|while|for|switch|case|catch|&&|\|\|)\b", source_code)
        complexity = 1 + len(branch_tokens)
        func_count = len(re.findall(r"\b(function\s+\w+|\w+\s*\([^)]*\)\s*\{)", source_code))
        class_count = len(re.findall(r"\bclass\s+\w+", source_code))
        max_depth = max(1, source_code.count("{") - source_code.count("}")) if "{" in source_code else 1
        max_loop_depth = min(3, len(re.findall(r"\b(for|while)\b", source_code)))
        node_types = branch_tokens

    if max_loop_depth == 0:
        time_complexity = "O(n log n)" if has_sorting else "O(1)"
    elif max_loop_depth == 1:
        time_complexity = "O(n log n)" if has_sorting else "O(n)"
    elif max_loop_depth == 2:
        time_complexity = "O(n^2)"
    else:
        time_complexity = f"O(n^{max_loop_depth})"

    has_alloc = bool(re.search(r"(\{\}|\[\]|dict\(|set\(|list\(|new\s+Map|new\s+Set|new\s+Array)", source_code))
    space_complexity = "O(n)" if has_alloc or max_loop_depth >= 1 else "O(1)"

    # Compute style score (0-100) based on line length, nesting depth, function decomposition, naming
    long_lines = sum(1 for l in lines if len(l) > 100)
    style_penalties = (
        max(0, (max_depth - 3) * 8)
        + min(20, long_lines * 4)
        + (10 if func_count == 0 and non_empty_loc > 15 else 0)
        + (10 if complexity > 12 else 0)
    )
    style_score = max(40, min(100, 95 - style_penalties))

    # Compute static efficiency score (0-100)
    if max_loop_depth <= 1:
        efficiency_score = 95 if not has_sorting else 88
    elif max_loop_depth == 2:
        efficiency_score = 72
    else:
        efficiency_score = max(40, 90 - max_loop_depth * 18)

    struct_str = ",".join(node_types[:200])
    structural_hash = hashlib.sha256(struct_str.encode()).hexdigest()[:16] if struct_str else "0000000000000000"
    rating = "Simple" if complexity <= 5 else "Moderate" if complexity <= 10 else "Complex"

    review_summary = (
        f"Estimated time complexity is {time_complexity} (space {space_complexity}) with "
        f"{rating.lower()} cyclomatic complexity ({complexity}) and max nesting depth {max_depth}. "
        + (
            "Clean modular structure and linear/near-linear algorithmic efficiency."
            if max_loop_depth <= 1 and style_score >= 80
            else "Consider reducing nested loops or decomposing complex branches to improve scalability and readability."
        )
    )

    return {
        "loc": loc,
        "non_empty_loc": non_empty_loc,
        "cyclomatic_complexity": complexity,
        "complexity_rating": rating,
        "function_count": func_count,
        "class_count": class_count,
        "max_nesting_depth": max_depth,
        "max_loop_depth": max_loop_depth,
        "time_complexity": time_complexity,
        "space_complexity": space_complexity,
        "style_score": style_score,
        "efficiency_score": efficiency_score,
        "code_review": review_summary,
        "ai_review": review_summary,
        "structural_ast_hash": structural_hash,
    }


async def run_test_cases(
    source_code: str,
    language: str,
    test_cases: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Run code against multiple test cases and calculate pass rate, efficiency, style, and scorecard."""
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
    metrics = analyze_code_metrics(source_code, language)

    avg_ms = total_time_ms / max(1, len(test_cases))
    runtime_factor = 1.0 if avg_ms < 250 else (0.9 if avg_ms < 750 else 0.75)
    efficiency_score = round(metrics["efficiency_score"] * runtime_factor) if passed_count > 0 else 0
    style_score = metrics["style_score"]
    overall_coding = round(0.65 * pass_percentage + 0.20 * efficiency_score + 0.15 * style_score) if passed_count > 0 else round(0.15 * style_score)

    scorecard = {
        "correctness": pass_percentage,
        "correctness_score": pass_percentage,
        "efficiency": efficiency_score,
        "efficiency_score": efficiency_score,
        "style": style_score,
        "style_score": style_score,
        "overall_score": overall_coding,
        "time_complexity": metrics["time_complexity"],
        "space_complexity": metrics["space_complexity"],
        "code_review": metrics["code_review"],
    }

    return {
        "all_passed": all_passed,
        "passed_count": passed_count,
        "total_test_cases": len(test_cases),
        "pass_percentage": pass_percentage,
        "total_time_ms": total_time_ms,
        "correctness_score": pass_percentage,
        "efficiency_score": efficiency_score,
        "style_score": style_score,
        "time_complexity": metrics["time_complexity"],
        "space_complexity": metrics["space_complexity"],
        "code_review": metrics["code_review"],
        "scorecard": scorecard,
        "metrics": metrics,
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
