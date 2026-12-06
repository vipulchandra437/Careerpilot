"""Seed a curated bank of classic DSA practice problems.

Idempotent: skips problems whose title already exists. Run with:
    python -m backend.seed_dsa

Problem statements are written in our own words — they are common CS exercises,
not copies of any commercial question bank. All problems are Python 3, stdin ->
stdout, with fixed deterministic expected outputs for the sandbox grader.
"""

import asyncio
import uuid
from datetime import datetime, timezone

from sqlalchemy import inspect, select, text

from backend.database import async_session, engine, Base
from backend.models.challenge import Challenge

DEFAULT_STARTER = """import sys


def solve():
    data = sys.stdin.read().split()
    # TODO: read the input and print the answer


if __name__ == "__main__":
    solve()
"""

LIST_STARTER = """import sys


class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = next


def solve():
    data = sys.stdin.read().split()
    # TODO: build the list, solve, then print values separated by spaces


if __name__ == "__main__":
    solve()
"""

TREE_STARTER = """import sys
from collections import deque


class TreeNode:
    def __init__(self, val=0, left=None, right=None):
        self.val = val
        self.left = left
        self.right = right


def build_tree(tokens):
    # tokens[0] is the count, the rest are level-order values ('N' = null)
    if not tokens or tokens[0] == 'N':
        return None
    root = TreeNode(int(tokens[0]))
    q = deque([root])
    i = 1
    while q and i < len(tokens):
        node = q.popleft()
        if i < len(tokens) and tokens[i] != 'N':
            node.left = TreeNode(int(tokens[i]))
            q.append(node.left)
        i += 1
        if i < len(tokens) and tokens[i] != 'N':
            node.right = TreeNode(int(tokens[i]))
            q.append(node.right)
        i += 1
    return root


def solve():
    tokens = sys.stdin.read().split()
    # TODO: use build_tree(tokens[1:]), solve, then print the answer


if __name__ == "__main__":
    solve()
"""


def _p(title, topic, difficulty, prompt, tests, complexity, starter=None, signature="def solve():"):
    return {
        "title": title,
        "skill": topic,
        "difficulty": difficulty,
        "prompt": prompt.strip(),
        "function_signature": signature,
        "starter_code": starter or DEFAULT_STARTER,
        "test_cases": [{"name": n, "stdin": s, "expected": e} for n, s, e in tests],
        "expected_time_complexity": complexity,
    }


PROBLEMS = [
    # ---------------------------- Arrays -----------------------------------
    _p("Largest Element", "arrays", "beginner", """
Read an integer n, followed by n integers on the same or following lines.
Print the largest of those integers.

Input: first line n; second line contains n space-separated integers.
Output: one integer, the maximum value.

Example
Input:
5
1 9 3 7 2
Output:
9
""", [("example", "5\n1 9 3 7 2", "9"), ("negatives", "4\n-5 -2 -9 -1", "-1"), ("single", "1\n42", "42")], "O(n) time, O(1) space"),

    _p("Second Largest Distinct", "arrays", "beginner", """
Read n and then n integers. Print the second largest DISTINCT value.
If no such value exists, print -1.

Example
Input:
6
4 1 7 7 3 5
Output:
5
""", [("example", "6\n4 1 7 7 3 5", "5"), ("none", "3\n2 2 2", "-1"), ("negatives", "5\n-1 -3 -2 -5 -4", "-2")], "O(n) time, O(1) space"),

    _p("Reverse the Array", "arrays", "beginner", """
Read n and then n integers. Print the same integers in reverse order,
separated by single spaces.

Example
Input:
5
1 2 3 4 5
Output:
5 4 3 2 1
""", [("example", "5\n1 2 3 4 5", "5 4 3 2 1"), ("single", "1\n9", "9"), ("negatives", "3\n-1 0 5", "5 0 -1")], "O(n) time, O(n) space"),

    _p("Push Zeroes to the End", "arrays", "beginner", """
Read n and then n integers. Print them with all zeroes moved to the end.
The relative order of the non-zero values must stay the same.

Example
Input:
6
0 1 0 3 12 0
Output:
1 3 12 0 0 0
""", [("example", "6\n0 1 0 3 12 0", "1 3 12 0 0 0"), ("no zeroes", "3\n1 2 3", "1 2 3"), ("all zeroes", "3\n0 0 0", "0 0 0")], "O(n) time, O(1) space"),

    _p("Maximum Subarray Sum", "arrays", "intermediate", """
Read n and then n integers. Print the largest sum of any contiguous
non-empty subarray.

Example
Input:
9
-2 1 -3 4 -1 2 1 -5 4
Output:
6
""", [("example", "9\n-2 1 -3 4 -1 2 1 -5 4", "6"), ("all negative", "4\n-5 -2 -9 -1", "-1"), ("single", "1\n7", "7")], "O(n) time, O(1) space"),

    _p("Rotate Array to the Right", "arrays", "intermediate", """
Read n, then n integers, then an integer k. Print the array after rotating
its elements k positions to the right. k may be larger than n.

Example
Input:
7
1 2 3 4 5 6 7
3
Output:
5 6 7 1 2 3 4
""", [("example", "7\n1 2 3 4 5 6 7\n3", "5 6 7 1 2 3 4"), ("k larger", "5\n1 2 3 4 5\n7", "4 5 1 2 3"), ("no rotation", "5\n1 2 3 4 5\n0", "1 2 3 4 5")], "O(n) time, O(n) space"),

    # ---------------------------- Strings ----------------------------------
    _p("Reverse the Order of Words", "strings", "beginner", """
Read one line of text. Print the words in reverse order, separated by
single spaces. Ignore leading, trailing and repeated spaces.

Example
Input:
the sky is blue
Output:
blue is sky the
""", [("example", "the sky is blue", "blue is sky the"), ("extra spaces", "  hello   world  ", "world hello"), ("one word", "alone", "alone")], "O(n) time, O(n) space"),

    _p("First Non-Repeating Character", "strings", "beginner", """
Read a lowercase string. Print the index of its first character that appears
exactly once, or -1 if every character repeats.

Example
Input:
leetcode
Output:
0
""", [("example", "leetcode", "0"), ("none", "aabb", "-1"), ("middle", "abcab", "2")], "O(n) time, O(1) space"),

    _p("Palindrome Check", "strings", "beginner", """
Read a line. Print true if it is a palindrome considering only letters and
digits and ignoring case, otherwise print false. Print an empty string as true.

Example
Input:
A man, a plan, a canal: Panama
Output:
true
""", [("example", "A man, a plan, a canal: Panama", "true"), ("false", "race a car", "false"), ("empty", "   ", "true")], "O(n) time, O(1) space"),

    _p("Count Vowels", "strings", "beginner", """
Read a line and print how many of its characters are vowels (a, e, i, o, u),
ignoring case.

Example
Input:
Hello World
Output:
3
""", [("example", "Hello World", "3"), ("none", "bcdfg", "0"), ("uppercase", "AEIOU", "5")], "O(n) time, O(1) space"),

    _p("Longest Unique Substring", "strings", "intermediate", """
Read a string. Print the length of the longest substring that contains no
repeated character.

Example
Input:
abcabcbb
Output:
3
""", [("example", "abcabcbb", "3"), ("all same", "bbbbb", "1"), ("mixed", "pwwkew", "3")], "O(n) time, O(k) space"),

    _p("Anagram Check", "strings", "beginner", """
Read two lines of lowercase letters. Print true if they are anagrams of each
other (same letters with the same counts), otherwise print false.

Example
Input:
listen
silent
Output:
true
""", [("example", "listen\nsilent", "true"), ("false", "rat\ncar", "false"), ("different length", "apple\napplepie", "false")], "O(n) time, O(1) space"),

    # ---------------------------- Hashing ----------------------------------
    _p("Two Sum", "hashing", "beginner", """
Read n, then n integers, then a target t. Print the two 0-based indices i and j
(i < j) whose values add up to t, separated by a space. Each test has exactly
one valid pair.

Example
Input:
4
2 7 11 15
9
Output:
0 1
""", [("example", "4\n2 7 11 15\n9", "0 1"), ("middle", "4\n3 2 4 6\n6", "1 2"), ("ends", "3\n5 1 9\n14", "0 2")], "O(n) time, O(n) space"),

    _p("Frequency Table", "hashing", "beginner", """
Read n and then n integers. For each distinct value in ascending order, print
one line containing the value and its frequency, separated by a space.

Example
Input:
6
3 1 2 3 2 3
Output:
1 1
2 2
3 3
""", [("example", "6\n3 1 2 3 2 3", "1 1\n2 2\n3 3"), ("negatives", "4\n-1 -1 0 0", "-1 2\n0 2"), ("single", "1\n7", "7 1")], "O(n log n) time, O(n) space"),

    # ------------------------ Stacks and queues ----------------------------
    _p("Balanced Brackets", "stacks", "beginner", """
Read a string made only of the characters ( ) [ ] { }. Print true if every
opening bracket is closed by the matching bracket in the correct order,
otherwise print false.

Example
Input:
()[]{}
Output:
true
""", [("example", "()[]{}", "true"), ("wrong order", "(]", "false"), ("nested", "([{}])", "true"), ("unclosed", "(((", "false")], "O(n) time, O(n) space"),

    _p("Evaluate Postfix Expression", "stacks", "intermediate", """
Read a postfix expression whose tokens are separated by spaces. Tokens are
integers or one of + - * /. Print the integer result. Division truncates toward
zero.

Example
Input:
2 3 +
Output:
5
""", [("example", "2 3 +", "5"), ("longer", "5 1 2 + 4 * + 3 -", "14"), ("single", "7", "7")], "O(n) time, O(n) space"),

    _p("First n Binary Numbers", "queues", "beginner", """
Read an integer n. Print the first n positive binary numbers as decimal-style
binary digits, separated by single spaces.

Example
Input:
5
Output:
1 10 11 100 101
""", [("example", "5", "1 10 11 100 101"), ("one", "1", "1"), ("ten", "4", "1 10 11 100")], "O(n) time, O(n) space"),

    # ---------------------- Sorting and searching --------------------------
    _p("Merge Two Sorted Arrays", "sorting", "beginner", """
Read n, then n sorted integers, then m, then m sorted integers. Print all the
values in one sorted non-decreasing sequence, separated by spaces.

Example
Input:
3
1 3 5
3
2 4 6
Output:
1 2 3 4 5 6
""", [("example", "3\n1 3 5\n3\n2 4 6", "1 2 3 4 5 6"), ("empty first", "0\n\n2\n1 2", "1 2"), ("duplicates", "2\n1 1\n2\n1 2", "1 1 1 2")], "O(n + m) time, O(n + m) space"),

    _p("Binary Search", "searching", "beginner", """
Read n, then n integers in ascending order, then a target. Print the index of
the target in the array, or -1 if it is not present.

Example
Input:
6
1 3 5 7 9 11
7
Output:
3
""", [("example", "6\n1 3 5 7 9 11\n7", "3"), ("missing", "5\n1 2 3 4 5\n6", "-1"), ("first", "4\n1 2 3 4\n1", "0")], "O(log n) time, O(1) space"),

    _p("Search in a Rotated Array", "searching", "intermediate", """
Read n, then n distinct integers that were sorted and then rotated, then a
target. Print the index of the target, or -1 if it is absent.

Example
Input:
5
4 5 6 7 0
0
Output:
4
""", [("example", "5\n4 5 6 7 0\n0", "4"), ("missing", "5\n4 5 6 7 0\n3", "-1"), ("not rotated", "4\n1 2 3 4\n3", "2")], "O(log n) time, O(1) space"),

    _p("Kth Largest Value", "sorting", "intermediate", """
Read n, then n integers, then k. Print the kth largest value. Repeated values
count separately.

Example
Input:
6
3 2 1 5 6 4
2
Output:
5
""", [("example", "6\n3 2 1 5 6 4\n2", "5"), ("duplicates", "5\n3 2 3 1 2\n2", "3"), ("first", "3\n7 2 9\n1", "9")], "O(n log n) time, O(n) space"),

    # ------------------------- Linked lists --------------------------------
    _p("Reverse a Linked List", "linked-list", "beginner", """
Read n and then n integers. Treat them as the values of a singly linked list
in the given order. Print the values of the reversed list, separated by spaces.

Example
Input:
4
1 2 3 4
Output:
4 3 2 1
""", [("example", "4\n1 2 3 4", "4 3 2 1"), ("single", "1\n5", "5"), ("two", "2\n1 2", "2 1")], "O(n) time, O(1) space", starter=LIST_STARTER),

    _p("Merge Two Sorted Lists", "linked-list", "beginner", """
Read n, then n sorted integers, then m, then m sorted integers. Treat each
group as a sorted singly linked list. Print the values of the merged sorted
list, separated by spaces.

Example
Input:
3
1 3 5
3
2 4 6
Output:
1 2 3 4 5 6
""", [("example", "3\n1 3 5\n3\n2 4 6", "1 2 3 4 5 6"), ("uneven", "2\n1 5\n3\n2 3 4", "1 2 3 4 5"), ("empty second", "2\n1 3\n0\n", "1 3")], "O(n + m) time, O(1) space", starter=LIST_STARTER),

    # ----------------------------- Trees -----------------------------------
    _p("Height of a Binary Tree", "trees", "beginner", """
Read n, then n level-order tokens describing a binary tree. A token is either
an integer or N for a missing node. Print the number of levels in the tree.

Example
Input:
7
3 9 20 N N 15 7
Output:
3
""", [("example", "7\n3 9 20 N N 15 7", "3"), ("single", "1\n5", "1"), ("left chain", "3\n1 2 N", "2")], "O(n) time, O(n) space", starter=TREE_STARTER),

    _p("Inorder Traversal", "trees", "beginner", """
Read n, then n level-order tokens describing a binary tree (N means missing).
Print the inorder traversal values separated by spaces.

Example
Input:
7
1 2 3 N N 4 5
Output:
2 1 4 3 5
""", [("example", "7\n1 2 3 N N 4 5", "2 1 4 3 5"), ("single", "1\n8", "8"), ("left chain", "3\n1 2 N", "2 1")], "O(n) time, O(n) space", starter=TREE_STARTER),

    # --------------------- Dynamic programming -----------------------------
    _p("Nth Fibonacci Number", "dynamic-programming", "beginner", """
Read an integer n >= 0. Print the nth Fibonacci number where F(0)=0 and F(1)=1.

Example
Input:
5
Output:
5
""", [("example", "5", "5"), ("ten", "10", "55"), ("zero", "0", "0")], "O(n) time, O(1) space"),

    _p("Climbing Stairs", "dynamic-programming", "beginner", """
There are n steps and you can climb either one or two steps at a time. Read n
and print the number of distinct ways to reach the top.

Example
Input:
3
Output:
3
""", [("example", "3", "3"), ("four", "4", "5"), ("one", "1", "1")], "O(n) time, O(1) space"),

    _p("House Robber", "dynamic-programming", "intermediate", """
Read n and then n house values in a row. A robber cannot take two neighbouring
houses. Print the maximum total value that can be taken.

Example
Input:
4
1 2 3 1
Output:
4
""", [("example", "4\n1 2 3 1", "4"), ("five", "5\n2 7 9 3 1", "12"), ("single", "1\n5", "5")], "O(n) time, O(1) space"),

    _p("Coin Change", "dynamic-programming", "intermediate", """
Read k, then k coin denominations, then a target amount. Print the fewest coins
needed to make exactly that amount, or -1 if it cannot be made. Each coin may
be used any number of times.

Example
Input:
3
1 2 5
11
Output:
3
""", [("example", "3\n1 2 5\n11", "3"), ("impossible", "2\n2 5\n3", "-1"), ("zero", "1\n1\n0", "0")], "O(k * amount) time, O(amount) space"),

    _p("Longest Increasing Subsequence", "dynamic-programming", "intermediate", """
Read n and then n integers. Print the length of the longest strictly increasing
subsequence (the elements need not be contiguous).

Example
Input:
7
10 9 2 5 3 7 101
Output:
4
""", [("example", "7\n10 9 2 5 3 7 101", "4"), ("sorted", "4\n1 2 3 4", "4"), ("same", "3\n5 5 5", "1")], "O(n^2) time, O(n) space"),

    # ----------------------- Graphs and matrices ---------------------------
    _p("Count Islands", "graphs", "intermediate", """
Read the number of rows r and columns c, then r strings of length c containing
only 0 (water) and 1 (land). Two land cells are connected horizontally or
vertically. Print the number of islands.

Example
Input:
4 5
11000
11000
00100
00011
Output:
3
""", [("example", "4 5\n11000\n11000\n00100\n00011", "3"), ("none", "2 2\n00\n00", "0"), ("one", "1 1\n1", "1")], "O(r * c) time, O(r * c) space"),

    _p("Spiral Order Traversal", "matrices", "intermediate", """
Read rows and cols, then the matrix values row by row. Print all values in
clockwise spiral order starting from the top-left corner, separated by spaces.

Example
Input:
3 3
1 2 3
4 5 6
7 8 9
Output:
1 2 3 6 9 8 7 4 5
""", [("example", "3 3\n1 2 3\n4 5 6\n7 8 9", "1 2 3 6 9 8 7 4 5"), ("two by two", "2 2\n1 2\n3 4", "1 2 4 3"), ("one row", "1 4\n1 2 3 4", "1 2 3 4")], "O(rows * cols) time, O(rows * cols) space"),

    # ----------------------- Math and bit tricks ---------------------------
    _p("Greatest Common Divisor", "math", "beginner", """
Read two positive integers and print their greatest common divisor.

Example
Input:
12 18
Output:
6
""", [("example", "12 18", "6"), ("coprime", "7 13", "1"), ("same", "9 9", "9")], "O(log min(a, b)) time, O(1) space"),

    _p("Prime Number Check", "math", "beginner", """
Read an integer n. Print true if n is prime, otherwise print false.

Example
Input:
17
Output:
true
""", [("example", "17", "true"), ("composite", "18", "false"), ("one", "1", "false"), ("two", "2", "true")], "O(sqrt(n)) time, O(1) space"),

    _p("Count Set Bits", "bit-manipulation", "beginner", """
Read a non-negative integer. Print the number of 1s in its binary form.

Example
Input:
11
Output:
3
""", [("example", "11", "3"), ("zero", "0", "0"), ("all ones", "255", "8")], "O(log n) time, O(1) space"),
]


# ---------------------------------------------------------------------------
# Extra problems: Medium/Hard coverage for the difficulty badges and progress
# bars. Written in our own words; stdin -> stdout; reference solution included.
# ---------------------------------------------------------------------------
PROBLEMS.extend([
    _p("Trapping Rain Water", "arrays", "advanced", """
Read n and then n non-negative integers representing a row of bars, where each
value is the height of one bar. Print the total amount of water trapped between
the bars after it rains.

Example
Input:
12
0 1 0 2 1 0 1 3 2 1 2 1
Output:
6
""", [("example", "12\n0 1 0 2 1 0 1 3 2 1 2 1", "6"), ("valley", "6\n4 2 0 3 2 5", "9"), ("ascending", "3\n1 2 3", "0"), ("single", "1\n5", "0")], "O(n) time, O(1) space"),

    _p("Longest Palindromic Substring", "strings", "intermediate", """
Read a lowercase string. Print the longest contiguous palindromic substring. If
more than one substring has the longest length, print the one that starts
earliest.

Example
Input:
babad
Output:
bab
""", [("example", "babad", "bab"), ("even", "cbbd", "bb"), ("single", "a", "a"), ("long", "forgeeksskeegfor", "geeksskeeg")], "O(n^2) time, O(1) space"),

    _p("Edit Distance", "dynamic-programming", "advanced", """
Read two lines of lowercase text. Print the minimum number of single-character
insertions, deletions or replacements needed to turn the first line into the
second.

Example
Input:
horse
ros
Output:
3
""", [("example", "horse\nros", "3"), ("classic", "intention\nexecution", "5"), ("similar", "kitten\nsitting", "3")], "O(m * n) time, O(n) space"),

    _p("Top K Frequent Values", "hashing", "intermediate", """
Read n, then n integers, then k. Print the k values that appear most often,
separated by spaces. Order by higher frequency first; when two values have the
same frequency, print the smaller value first.

Example
Input:
6
1 1 1 2 2 3
2
Output:
1 2
""", [("example", "6\n1 1 1 2 2 3\n2", "1 2"), ("tie", "4\n4 4 5 5\n2", "4 5"), ("one", "5\n7 7 8 8 9\n1", "7")], "O(n log n) time, O(n) space"),

    _p("Number of Provinces", "graphs", "intermediate", """
Read n, then n rows of n values (0 or 1) describing an undirected adjacency
matrix of cities. A 1 means the two cities are directly connected. Print the
number of connected groups (provinces).

Example
Input:
3
1 1 0
1 1 0
0 0 1
Output:
2
""", [("example", "3\n1 1 0\n1 1 0\n0 0 1", "2"), ("separate", "3\n1 0 0\n0 1 0\n0 0 1", "3"), ("single", "1\n1", "1")], "O(n^2) time, O(n) space"),

    _p("Sliding Window Maximum", "queues", "advanced", """
Read n, then n integers, then k. For every contiguous window of length k, print
the largest value in that window, separated by spaces.

Example
Input:
8
1 3 -1 -3 5 3 6 7
3
Output:
3 3 5 5 6 7
""", [("example", "8\n1 3 -1 -3 5 3 6 7\n3", "3 3 5 5 6 7"), ("decreasing", "4\n9 8 7 6\n2", "9 8 7"), ("single", "1\n4\n1", "4")], "O(n) time, O(k) space"),
])


# ---------------------------------------------------------------------------
# Curated metadata. `solution` is the reference implementation: verify_bank()
# runs it against every test case, so a problem is never seeded with an
# expected output that a real solution does not produce (RULES.md verification).
# ---------------------------------------------------------------------------

_GENERIC_STARTERS = {
    "javascript": """const data = require("fs").readFileSync(0, "utf8").split(/\\s+/).filter(Boolean);
// TODO: parse `data`, compute the answer, then print it
console.log("");
""",
    "java": """import java.io.*;
import java.util.*;

public class Main {
    public static void main(String[] args) throws IOException {
        BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
        // TODO: parse input, compute the answer, then print it
    }
}
""",
    "cpp": """#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    // TODO: read input, compute the answer, then print it
    return 0;
}
""",
}


def _meta(concept, approach, algorithm, solution, companies=()):
    return {
        "hints": [concept, approach, algorithm],
        "solution": solution.strip(),
        "companies": list(companies),
    }


_BANK_META = {
    "Largest Element": _meta(
        "You only need one pass over the values.",
        "Keep a running maximum instead of sorting.",
        "Start with the first value as the best. For every later value, replace best when it is larger, then print best.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    print(max(map(int, data[1:1 + n])))

solve()
""",
        ["Northstar Labs", "Bridgeworks"],
    ),
    "Second Largest Distinct": _meta(
        "Duplicate values must not count as separate ranks.",
        "De-duplicate first, then find the runner-up.",
        "Build a sorted set of the values. If it has fewer than two entries print -1, otherwise print the second-largest entry.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = sorted(set(map(int, data[1:1 + n])))
    print(values[-2] if len(values) > 1 else -1)

solve()
""",
        ["Cobalt Systems"],
    ),
    "Reverse the Array": _meta(
        "The output is the input read from the other end.",
        "You can reverse in place or build the output backwards.",
        "Read the n values, print them in reverse order separated by spaces.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n]))
    print(*values[::-1])

solve()
""",
    ),
    "Push Zeroes to the End": _meta(
        "Non-zero values keep their relative order.",
        "Collect the non-zero values, then pad with zeroes.",
        "Partition into non-zero values and zeroes, concatenate them, then print the result.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n]))
    non_zero = [x for x in values if x != 0]
    result = non_zero + [0] * (n - len(non_zero))
    print(*result)

solve()
""",
        ["Brightloop"],
    ),
    "Maximum Subarray Sum": _meta(
        "The best subarray either extends the previous one or starts fresh.",
        "Track the best sum ending at the current position.",
        "Use Kadane's algorithm: current = max(value, current + value); best = max(best, current).",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n]))
    best = current = values[0]
    for value in values[1:]:
        current = max(value, current + value)
        best = max(best, current)
    print(best)

solve()
""",
        ["Atlas Cloud", "Meridian Bank"],
    ),
    "Rotate Array to the Right": _meta(
        "Rotating by n positions returns the original order.",
        "Reduce k modulo n, then split the array at n - k.",
        "Take the last k values and place them before the first n - k values, then print.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n]))
    k = int(data[1 + n]) % n
    rotated = values[-k:] + values[:-k] if k else values
    print(*rotated)

solve()
""",
    ),
    "Reverse the Order of Words": _meta(
        "Word order reverses; characters inside each word do not.",
        "Split the line into words, then reverse the list.",
        "Use split() to drop extra spaces, reverse the resulting words, and join them with single spaces.",
        """
import sys

def solve():
    words = sys.stdin.readline().split()
    print(" ".join(reversed(words)))

solve()
""",
        ["Pixel Harbor"],
    ),
    "First Non-Repeating Character": _meta(
        "You need to know how often each character appears.",
        "Count characters, then scan left to right for the first count of one.",
        "Build a frequency map, then return the index of the first character whose count is exactly one, or -1.",
        """
import sys
from collections import Counter

def solve():
    text = sys.stdin.read().strip()
    counts = Counter(text)
    print(next((i for i, ch in enumerate(text) if counts[ch] == 1), -1))

solve()
""",
    ),
    "Palindrome Check": _meta(
        "Ignore anything that is not a letter or digit, and ignore case.",
        "Build a cleaned string, then compare it with its reverse.",
        "Keep only alphanumeric characters in lowercase; print true when the cleaned string equals its reverse.",
        """
import sys

def solve():
    cleaned = "".join(ch.lower() for ch in sys.stdin.read() if ch.isalnum())
    print("true" if cleaned == cleaned[::-1] else "false")

solve()
""",
        ["Quiet Desk"],
    ),
    "Count Vowels": _meta(
        "Only five letters count, in either case.",
        "Scan every character once.",
        "Lowercase each character and count how many are in the set a, e, i, o, u.",
        """
import sys

def solve():
    print(sum(ch.lower() in "aeiou" for ch in sys.stdin.read()))

solve()
""",
    ),
    "Longest Unique Substring": _meta(
        "A sliding window can avoid re-checking substrings.",
        "Grow the window until a character repeats, then move its start past the last copy.",
        "Store the last index of each character. When the current character was seen inside the window, move start to last + 1; track the largest window.",
        """
import sys

def solve():
    text = sys.stdin.read().strip()
    last = {}
    start = 0
    best = 0
    for i, ch in enumerate(text):
        if ch in last and last[ch] >= start:
            start = last[ch] + 1
        last[ch] = i
        best = max(best, i - start + 1)
    print(best)

solve()
""",
        ["Northstar Labs"],
    ),
    "Anagram Check": _meta(
        "Anagrams have the same letter counts.",
        "Compare frequency tables instead of sorting.",
        "Count the characters in both lines and print true when the two counts are equal.",
        """
import sys
from collections import Counter

def solve():
    first, second = sys.stdin.read().split()
    print("true" if Counter(first) == Counter(second) else "false")

solve()
""",
    ),
    "Two Sum": _meta(
        "For each value, you want its complement to a target.",
        "Remember values you have already seen.",
        "Walk the array once; if target - value is in the map, print its stored index and the current index; otherwise store the current value.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n]))
    target = int(data[1 + n])
    seen = {}
    for i, value in enumerate(values):
        if target - value in seen:
            print(seen[target - value], i)
            return
        seen[value] = i

solve()
""",
        ["Brightloop", "Bridgeworks"],
    ),
    "Frequency Table": _meta(
        "The output is ordered by value, not by first appearance.",
        "Count values, then iterate over the sorted distinct keys.",
        "Build a frequency map, sort its keys, and print each key with its count on its own line.",
        """
import sys
from collections import Counter

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    counts = Counter(map(int, data[1:1 + n]))
    print("\\n".join(f"{value} {counts[value]}" for value in sorted(counts)))

solve()
""",
    ),
    "Balanced Brackets": _meta(
        "The most recent opening bracket must close first.",
        "Use a stack of opening brackets.",
        "Push openers. For a closer, pop and check it matches; at the end the stack must be empty.",
        """
import sys

def solve():
    text = sys.stdin.read().strip()
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = []
    ok = True
    for ch in text:
        if ch in "([{":
            stack.append(ch)
        elif ch in pairs:
            if not stack or stack.pop() != pairs[ch]:
                ok = False
                break
    print("true" if ok and not stack else "false")

solve()
""",
        ["Cobalt Systems", "Atlas Cloud"],
    ),
    "Evaluate Postfix Expression": _meta(
        "Operands come before their operator in postfix.",
        "Push numbers; when an operator appears, pop its two operands.",
        "Evaluate with a stack. For division, truncate toward zero.",
        """
import sys

def solve():
    tokens = sys.stdin.read().split()
    stack = []
    for token in tokens:
        if token in "+-*/":
            b = stack.pop()
            a = stack.pop()
            if token == "+":
                stack.append(a + b)
            elif token == "-":
                stack.append(a - b)
            elif token == "*":
                stack.append(a * b)
            else:
                stack.append(int(a / b))
        else:
            stack.append(int(token))
    print(stack[-1])

solve()
""",
    ),
    "First n Binary Numbers": _meta(
        "Every positive integer has a binary form.",
        "Generate the binary text for 1 through n.",
        "Use bin(i)[2:] for i from 1 to n and join the results with spaces.",
        """
import sys

def solve():
    n = int(sys.stdin.read().split()[0])
    print(" ".join(bin(i)[2:] for i in range(1, n + 1)))

solve()
""",
    ),
    "Merge Two Sorted Arrays": _meta(
        "Both inputs are already sorted.",
        "Merge them in one pass, or concatenate and sort for a simple solution.",
        "Read both arrays using the counts, combine them, sort, and print the values.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    p = 0
    n = int(data[p]); p += 1
    first = list(map(int, data[p:p + n])); p += n
    m = int(data[p]); p += 1
    second = list(map(int, data[p:p + m]))
    print(*sorted(first + second))

solve()
""",
    ),
    "Binary Search": _meta(
        "The array is sorted, so half the remaining values can be discarded each step.",
        "Keep a low and high index and check the middle.",
        "Standard binary search: compare the middle value with the target, then move low or high; print the matching index or -1.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n]))
    target = int(data[1 + n])
    low, high, answer = 0, n - 1, -1
    while low <= high:
        mid = (low + high) // 2
        if values[mid] == target:
            answer = mid
            break
        if values[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    print(answer)

solve()
""",
        ["Meridian Bank"],
    ),
    "Search in a Rotated Array": _meta(
        "A rotated sorted array has one sorted half at every midpoint.",
        "Decide which half is sorted, then check whether the target lies inside it.",
        "Binary search: if the left half is sorted and contains the target, search left; otherwise search right.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n]))
    target = int(data[1 + n])
    low, high, answer = 0, n - 1, -1
    while low <= high:
        mid = (low + high) // 2
        if values[mid] == target:
            answer = mid
            break
        if values[low] <= values[mid]:
            if values[low] <= target < values[mid]:
                high = mid - 1
            else:
                low = mid + 1
        else:
            if values[mid] < target <= values[high]:
                low = mid + 1
            else:
                high = mid - 1
    print(answer)

solve()
""",
    ),
    "Kth Largest Value": _meta(
        "Sorting once gives every rank at the same time.",
        "Sort descending, then take index k - 1.",
        "Repeated values count separately, so a plain descending sort is enough.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = sorted(map(int, data[1:1 + n]), reverse=True)
    k = int(data[1 + n])
    print(values[k - 1])

solve()
""",
    ),
    "Reverse a Linked List": _meta(
        "In a singly linked list each node only knows its next node.",
        "Reversing the list means reversing the direction of every next pointer.",
        "For stdin problems the values are given in order, so print them in reverse order.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    print(*list(map(int, data[1:1 + n]))[::-1])

solve()
""",
    ),
    "Merge Two Sorted Lists": _meta(
        "Both lists are sorted, so the next smallest value is at one of the two fronts.",
        "Merge the two sequences in order.",
        "Read both groups using their counts, combine the values, sort, and print.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    p = 0
    n = int(data[p]); p += 1
    first = list(map(int, data[p:p + n])); p += n
    m = int(data[p]); p += 1
    second = list(map(int, data[p:p + m]))
    print(*sorted(first + second))

solve()
""",
    ),
    "Height of a Binary Tree": _meta(
        "The height of a tree is one more than the taller child.",
        "Build the tree from level-order tokens, then recurse.",
        "Build nodes with a queue, then height(node) = 0 for empty, otherwise 1 + max(height(left), height(right)).",
        """
import sys
from collections import deque

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    tokens = data[1:1 + n]
    if not tokens or tokens[0] == "N":
        print(0)
        return

    class Node:
        def __init__(self, value):
            self.value = value
            self.left = None
            self.right = None

    root = Node(int(tokens[0]))
    queue = deque([root])
    i = 1
    while queue and i < n:
        node = queue.popleft()
        if i < n and tokens[i] != "N":
            node.left = Node(int(tokens[i]))
            queue.append(node.left)
        i += 1
        if i < n and tokens[i] != "N":
            node.right = Node(int(tokens[i]))
            queue.append(node.right)
        i += 1

    def height(node):
        return 0 if node is None else 1 + max(height(node.left), height(node.right))

    print(height(root))

solve()
""",
    ),
    "Inorder Traversal": _meta(
        "Inorder means left subtree, then node, then right subtree.",
        "Build the tree, then recurse in that order.",
        "Collect values with an inorder walk and print them separated by spaces.",
        """
import sys
from collections import deque

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    tokens = data[1:1 + n]
    if not tokens or tokens[0] == "N":
        print("")
        return

    class Node:
        def __init__(self, value):
            self.value = value
            self.left = None
            self.right = None

    root = Node(int(tokens[0]))
    queue = deque([root])
    i = 1
    while queue and i < n:
        node = queue.popleft()
        if i < n and tokens[i] != "N":
            node.left = Node(int(tokens[i]))
            queue.append(node.left)
        i += 1
        if i < n and tokens[i] != "N":
            node.right = Node(int(tokens[i]))
            queue.append(node.right)
        i += 1

    out = []

    def walk(node):
        if node is None:
            return
        walk(node.left)
        out.append(str(node.value))
        walk(node.right)

    walk(root)
    print(" ".join(out))

solve()
""",
    ),
    "Nth Fibonacci Number": _meta(
        "Each Fibonacci number depends only on the two before it.",
        "Keep two variables instead of an array.",
        "Start with 0 and 1, advance n times, then print the first variable.",
        """
import sys

def solve():
    n = int(sys.stdin.read().split()[0])
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    print(a)

solve()
""",
    ),
    "Climbing Stairs": _meta(
        "The number of ways follows the Fibonacci pattern.",
        "Like Fibonacci, only the last two counts matter.",
        "Start with 1 and 1; repeat n times a, b = b, a + b; print a.",
        """
import sys

def solve():
    n = int(sys.stdin.read().split()[0])
    a, b = 1, 1
    for _ in range(n):
        a, b = b, a + b
    print(a)

solve()
""",
    ),
    "House Robber": _meta(
        "Taking a house means skipping its neighbour.",
        "Track the best total with and without the previous house.",
        "For each value, new best = max(previous best, best before previous + value).",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n]))
    prev = current = 0
    for value in values:
        prev, current = current, max(current, prev + value)
    print(current)

solve()
""",
    ),
    "Coin Change": _meta(
        "The fewest coins for an amount depends on smaller amounts.",
        "Build a table from 0 up to the target amount.",
        "dp[x] = smallest coins to make x. For each amount try every coin; mark unreachable amounts and print -1.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    k = int(data[0])
    coins = list(map(int, data[1:1 + k]))
    amount = int(data[1 + k])
    unreachable = amount + 1
    dp = [0] + [unreachable] * amount
    for x in range(1, amount + 1):
        for coin in coins:
            if coin <= x:
                dp[x] = min(dp[x], dp[x - coin] + 1)
    print(dp[amount] if dp[amount] <= amount else -1)

solve()
""",
        ["Meridian Bank"],
    ),
    "Longest Increasing Subsequence": _meta(
        "Elements of a subsequence keep their order but need not touch.",
        "For each position, the best length ends with that value.",
        "dp[i] = 1 + max(dp[j]) over j < i with a[j] < a[i]; print the largest dp entry.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n]))
    dp = [1] * n
    for i in range(n):
        for j in range(i):
            if values[j] < values[i]:
                dp[i] = max(dp[i], dp[j] + 1)
    print(max(dp) if n else 0)

solve()
""",
    ),
    "Count Islands": _meta(
        "Land connects horizontally and vertically, not diagonally.",
        "Flood fill each unvisited land cell.",
        "For every land cell, start a DFS that marks the whole island as water; count how many DFS calls start.",
        """
import sys

def solve():
    sys.setrecursionlimit(10000)
    data = sys.stdin.read().split()
    rows = int(data[0])
    cols = int(data[1])
    grid = [list(row) for row in data[2:2 + rows]]

    def sink(i, j):
        if i < 0 or j < 0 or i >= rows or j >= cols or grid[i][j] != "1":
            return
        grid[i][j] = "0"
        sink(i + 1, j)
        sink(i - 1, j)
        sink(i, j + 1)
        sink(i, j - 1)

    islands = 0
    for i in range(rows):
        for j in range(cols):
            if grid[i][j] == "1":
                islands += 1
                sink(i, j)
    print(islands)

solve()
""",
        ["Signal Lab"],
    ),
    "Spiral Order Traversal": _meta(
        "Walk the outer ring, then the next ring, shrinking the bounds.",
        "Keep top, bottom, left and right boundaries.",
        "Traverse right, down, left, up; after each direction move that boundary inward.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    rows = int(data[0])
    cols = int(data[1])
    values = list(map(int, data[2:2 + rows * cols]))
    matrix = [values[i * cols:(i + 1) * cols] for i in range(rows)]
    top, bottom, left, right = 0, rows - 1, 0, cols - 1
    out = []
    while top <= bottom and left <= right:
        for j in range(left, right + 1):
            out.append(matrix[top][j])
        top += 1
        for i in range(top, bottom + 1):
            out.append(matrix[i][right])
        right -= 1
        if top <= bottom:
            for j in range(right, left - 1, -1):
                out.append(matrix[bottom][j])
            bottom -= 1
        if left <= right:
            for i in range(bottom, top - 1, -1):
                out.append(matrix[i][left])
            left += 1
    print(*out)

solve()
""",
    ),
    "Greatest Common Divisor": _meta(
        "A common divisor of a and b also divides a mod b.",
        "Use the Euclidean algorithm.",
        "Replace (a, b) with (b, a mod b) until b is 0; the answer is a.",
        """
import sys
import math

def solve():
    a, b = map(int, sys.stdin.read().split()[:2])
    print(math.gcd(a, b))

solve()
""",
    ),
    "Prime Number Check": _meta(
        "A prime has no divisor other than 1 and itself.",
        "You only need to test divisors up to the square root.",
        "If n is at most 1 print false; otherwise test every divisor from 2 to sqrt(n); print true only when none divides n.",
        """
import sys

def solve():
    n = int(sys.stdin.read().split()[0])
    prime = n > 1 and all(n % d for d in range(2, int(n ** 0.5) + 1))
    print("true" if prime else "false")

solve()
""",
    ),
    "Count Set Bits": _meta(
        "Every 1 in the binary form is a set bit.",
        "Convert to binary and count the ones.",
        "Use bin(n) and count the '1' characters.",
        """
import sys

def solve():
    n = int(sys.stdin.read().split()[0])
    print(bin(n).count("1"))

solve()
""",
    ),
    "Trapping Rain Water": _meta(
        "Water above a bar is limited by the shorter tallest wall on either side.",
        "Track the tallest bar seen from the left and from the right.",
        "Two pointers: always move the shorter side; add the gap between that side's maximum and the current height.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    heights = list(map(int, data[1:1 + n]))
    if n < 3:
        print(0)
        return
    left, right = 0, n - 1
    left_max = right_max = water = 0
    while left < right:
        if heights[left] < heights[right]:
            if heights[left] >= left_max:
                left_max = heights[left]
            else:
                water += left_max - heights[left]
            left += 1
        else:
            if heights[right] >= right_max:
                right_max = heights[right]
            else:
                water += right_max - heights[right]
            right -= 1
    print(water)

solve()
""",
        ["Aster Research", "Atlas Cloud"],
    ),
    "Longest Palindromic Substring": _meta(
        "A palindrome mirrors around its center.",
        "Try every center, including between two characters.",
        "Expand around each center while the ends match; keep the longest run, preferring the earlier start.",
        """
import sys

def solve():
    text = sys.stdin.read().strip()
    if not text:
        print("")
        return
    best_start, best_len = 0, 1

    def expand(left, right):
        nonlocal best_start, best_len
        while left >= 0 and right < len(text) and text[left] == text[right]:
            if right - left + 1 > best_len:
                best_len = right - left + 1
                best_start = left
            left -= 1
            right += 1

    for i in range(len(text)):
        expand(i, i)
        expand(i, i + 1)
    print(text[best_start:best_start + best_len])

solve()
""",
        ["Pixel Harbor"],
    ),
    "Edit Distance": _meta(
        "Each edit changes one prefix relationship.",
        "Compare prefixes: dp[i][j] is the cost to turn the first i characters into the first j.",
        "Use rolling rows; a match keeps the diagonal value, otherwise take 1 + the cheapest of replace, delete, or insert.",
        """
import sys

def solve():
    words = sys.stdin.read().split()
    a = words[0] if words else ""
    b = words[1] if len(words) > 1 else ""
    n = len(b)
    dp = list(range(n + 1))
    for i in range(1, len(a) + 1):
        previous = dp[0]
        dp[0] = i
        for j in range(1, n + 1):
            current = dp[j]
            if a[i - 1] == b[j - 1]:
                dp[j] = previous
            else:
                dp[j] = 1 + min(previous, dp[j], dp[j - 1])
            previous = current
    print(dp[n])

solve()
""",
        ["Aster Research"],
    ),
    "Top K Frequent Values": _meta(
        "You need counts first, then a ranking.",
        "Sort distinct values by count and value.",
        "Count with a map, sort keys by (-count, value), and print the first k.",
        """
import sys
from collections import Counter

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n]))
    k = int(data[1 + n])
    counts = Counter(values)
    ranked = sorted(counts, key=lambda value: (-counts[value], value))
    print(" ".join(map(str, ranked[:k])))

solve()
""",
        ["Bridgeworks", "Northstar Labs"],
    ),
    "Number of Provinces": _meta(
        "A province is one connected group of cities.",
        "Flood fill the adjacency matrix from each unvisited city.",
        "For every unvisited city, start a DFS over its 1-entries and count each start.",
        """
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n * n]))
    grid = [values[i * n:(i + 1) * n] for i in range(n)]
    seen = [False] * n

    def visit(city):
        seen[city] = True
        for other in range(n):
            if grid[city][other] == 1 and not seen[other]:
                visit(other)

    provinces = 0
    for city in range(n):
        if not seen[city]:
            provinces += 1
            visit(city)
    print(provinces)

solve()
""",
        ["Civic Tech Office"],
    ),
    "Sliding Window Maximum": _meta(
        "Consecutive windows overlap heavily.",
        "Keep candidate indices in decreasing value order.",
        "Use a deque: pop smaller values from the back, drop indices that left the window, and read the front as the maximum.",
        """
import sys
from collections import deque

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    values = list(map(int, data[1:1 + n]))
    k = int(data[1 + n])
    window = deque()
    out = []
    for i, value in enumerate(values):
        while window and values[window[-1]] <= value:
            window.pop()
        window.append(i)
        if window[0] <= i - k:
            window.popleft()
        if i >= k - 1:
            out.append(values[window[0]])
    print(" ".join(map(str, out)))

solve()
""",
        ["Signal Lab", "Atlas Cloud"],
    ),
}


def _slugify(title: str) -> str:
    return "-".join("".join(ch.lower() if ch.isalnum() else " " for ch in title).split())


def apply_curated_metadata() -> None:
    """Attach curated fields to every PROBLEMS entry and validate the bank."""
    starters = {"python": None, **_GENERIC_STARTERS}
    seen_slugs: set[str] = set()
    for index, spec in enumerate(PROBLEMS, start=1):
        meta = _BANK_META.get(spec["title"])
        if meta is None:
            raise ValueError(f"missing curated metadata for {spec['title']!r}")
        slug = _slugify(spec["title"])
        if slug in seen_slugs:
            raise ValueError(f"duplicate slug {slug!r}")
        seen_slugs.add(slug)

        spec["slug"] = slug
        spec["source"] = "curated"
        spec["problem_number"] = index
        spec["hints"] = meta["hints"]
        spec["solutions"] = {"python": meta["solution"]}
        spec["companies"] = meta["companies"]
        spec["starter_templates"] = {
            language: (spec["starter_code"] if language == "python" else starter)
            for language, starter in starters.items()
        }
        # Keep the first two cases public for Run; grade the rest on Submit.
        for position, case in enumerate(spec["test_cases"]):
            case["hidden"] = position >= 2


apply_curated_metadata()


async def _ensure_challenge_columns(conn) -> None:
    """Add studio columns to a database that predates the model change."""
    columns = await conn.run_sync(
        lambda c: [col["name"] for col in inspect(c).get_columns("challenges")]
    )
    additions = {
        "language": "VARCHAR(32) NOT NULL DEFAULT 'python'",
        "slug": "VARCHAR(160)",
        "source": "VARCHAR(20) NOT NULL DEFAULT 'generated'",
        "problem_number": "INTEGER",
        "hints": "JSON NOT NULL DEFAULT '[]'",
        "solutions": "JSON NOT NULL DEFAULT '{}'",
        "starter_templates": "JSON NOT NULL DEFAULT '{}'",
        "companies": "JSON NOT NULL DEFAULT '[]'",
    }
    for name, ddl in additions.items():
        if name not in columns:
            await conn.execute(text(f"ALTER TABLE challenges ADD COLUMN {name} {ddl}"))
    await conn.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_challenges_slug ON challenges (slug)"
    ))


def _load_leetcode_catalog() -> list[dict]:
    import json
    from pathlib import Path

    path = Path(__file__).with_name("leetcode_catalog.json")
    if not path.exists():
        path = Path(__file__).with_name("data") / "leetcode_catalog.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


async def ensure_dsa_challenges() -> int:
    """Make the curated bank available and up to date on whichever DB is used.

    Idempotent: inserts missing titles and refreshes the curated fields on rows
    that already exist (so databases seeded before the studio fields still get
    hints, solutions, slugs and hidden-test flags). Student attempts, bookmarks
    and progress are separate tables and are never touched.
    """
    async with engine.begin() as conn:
        await _ensure_challenge_columns(conn)

    async with async_session() as db:
        existing = {
            challenge.title: challenge
            for challenge in (await db.execute(select(Challenge))).scalars().all()
        }
        added = 0
        for spec in PROBLEMS:
            challenge = existing.get(spec["title"])
            if challenge is None:
                challenge = Challenge(
                    id=str(uuid.uuid4()),
                    target_role_id="general",
                    title=spec["title"],
                    created_at=datetime.now(timezone.utc),
                )
                db.add(challenge)
                added += 1
            challenge.skill = spec["skill"]
            challenge.difficulty = spec["difficulty"]
            challenge.prompt = spec["prompt"]
            challenge.function_signature = spec["function_signature"]
            challenge.starter_code = spec["starter_code"]
            challenge.language = "python"
            challenge.test_cases = spec["test_cases"]
            challenge.expected_time_complexity = spec["expected_time_complexity"]
            challenge.slug = spec["slug"]
            challenge.source = "curated"
            challenge.problem_number = spec["problem_number"]
            challenge.hints = spec["hints"]
            challenge.solutions = spec["solutions"]
            challenge.starter_templates = spec["starter_templates"]
            challenge.companies = spec["companies"]

        # LeetCode catalog (metadata only, no copied statements). Browse-only.
        catalog = _load_leetcode_catalog()
        if catalog:
            existing_slugs = {
                row for row in (await db.execute(select(Challenge.slug))).scalars().all() if row
            }
            existing_titles = {t.lower() for t in (
                await db.execute(select(Challenge.title))
            ).scalars().all() if t}
            for item in catalog:
                slug = item.get("slug")
                title = item.get("title")
                if not slug or not title or slug in existing_slugs or title.lower() in existing_titles:
                    continue
                topic = (item.get("t") or ["algorithms"])[0]
                db.add(Challenge(
                    id=str(uuid.uuid4()),
                    target_role_id="general",
                    slug=slug,
                    source="leetcode",
                    problem_number=item.get("n"),
                    title=title,
                    skill=topic.lower().replace(" ", "-"),
                    difficulty=item.get("d") or "intermediate",
                    prompt=f"Solve \"{title}\" on LeetCode.\n\nLeetCode: https://leetcode.com/problems/{slug}/\n\nThis entry is a catalog listing. Open it on LeetCode to view the full problem and submit there.",
                    function_signature="",
                    starter_code="",
                    language="python",
                    test_cases=[],
                    hints=[],
                    solutions={},
                    starter_templates={},
                    companies=[],
                    created_at=datetime.now(timezone.utc),
                ))
                existing_slugs.add(slug)
                existing_titles.add(title.lower())
                added += 1
        await db.commit()
        return added


def verify_bank(problems: list[dict] | None = None) -> list[str]:
    """Run every reference solution against all its test cases, offline.

    The reference solutions are trusted in-repo code (not user submissions), so
    they run in a short-lived subprocess with a timeout. This keeps the release
    gate deterministic and independent of the execution service: a problem whose
    expected output does not match a real solution is reported and blocks the
    seed instead of shipping wrong answers.
    """
    import subprocess
    import sys

    failures: list[str] = []
    for spec in problems if problems is not None else PROBLEMS:
        code = spec["solutions"]["python"]
        for test in spec["test_cases"]:
            try:
                proc = subprocess.run(
                    [sys.executable, "-c", code],
                    input=test.get("stdin", ""),
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
            except subprocess.TimeoutExpired:
                failures.append(f"{spec['title']} [{test.get('name')}]: timed out")
                continue
            actual = proc.stdout.replace("\r\n", "\n").rstrip("\n")
            expected = str(test.get("expected", "")).replace("\r\n", "\n").rstrip("\n")
            if proc.returncode != 0:
                failures.append(
                    f"{spec['title']} [{test.get('name')}]: exit {proc.returncode} — {proc.stderr.strip()[:200]}"
                )
            elif actual != expected:
                failures.append(
                    f"{spec['title']} [{test.get('name')}]: expected {expected!r}, got {actual!r}"
                )
    return failures


async def main() -> None:
    import sys

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    if "--verify" in sys.argv:
        failures = await asyncio.to_thread(verify_bank)
        if failures:
            print("DSA reference verification FAILED:")
            for failure in failures:
                print(f" - {failure}")
            raise SystemExit(1)
        print(f"DSA reference verification passed for {len(PROBLEMS)} problems")
        return

    added = await ensure_dsa_challenges()
    print(f"DSA seed: {added} added, {len(PROBLEMS) - added} refreshed")


if __name__ == "__main__":
    asyncio.run(main())
