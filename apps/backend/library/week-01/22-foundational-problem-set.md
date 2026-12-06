---
id: w01-foundational-problem-set
title: Day 6 problem set. Five foundational array/string problems
week: 1
days: [6]
covers: ["6.0", "6.1"]
topics: ["Explain time/space complexity for each solution", "Timed solving practice and redo incorrect problems", "Frequency counting; hash maps and hash sets"]
minutes: 90
summary: Five graded problems with progressive hints, edge cases and reference solutions to compare against. Attempt first, peek last.
---

## Why this matters
Day 6 is where Week 1 becomes skill: you solve independently, say the complexity out loud, and find out what you really know. XP and the Level 2 gate reward *independent* solves with a recorded approach. So the order below matters: **attempt → hint → reference**.

## Core ideas
**How to use this page**
1. Read one problem. Set a 20-minute timer. Solve it **without** the hints.
2. Stuck after 10 minutes? Read **Hint 1 only**, then try again. Hints are progressive; using one means you log the solve as *assisted* (no XP) unless you re-solve it cleanly later.
3. Write your own tests first (the edge cases are listed), then your solution, then state time/space aloud.
4. Only then compare with the reference solution. Different is fine; wrong complexity is not.
5. Log it in Orbit: **Today → DSA solve** (approach in your own words, complexity, independent yes/no). Add every miss to `mistakes.md`.

**Complexity answers to commit to memory** are shown with each problem. Say yours *before* you read them.

## Worked examples
### 1 · Contains Duplicate
*Return `True` if any value appears at least twice.* Edge cases: `[]`, one element, all equal.
- Hint 1: what do you need to remember about numbers you've already seen?
- Hint 2: which structure answers "have I seen this?" in O(1)?
- Expected: **O(n) time, O(n) space** (brute force is O(n²) / O(1); sorting is O(n log n)).

### 2 · Valid Anagram
*Do two strings contain exactly the same characters with the same counts?* Edge cases: different lengths, empty strings, repeated letters.
- Hint 1: if the lengths differ, you're done.
- Hint 2: count characters in one pass.
- Expected: **O(n) time, O(k) space** (O(1) for a fixed alphabet).

### 3 · Two Sum
*Return indexes of two numbers that add to `target`; exactly one answer exists.* Edge cases: duplicates (`[3, 3]`, target 6), negatives, answer at the ends.
- Hint 1: for each `v`, what number would complete it?
- Hint 2: store what you've seen with its index; check *before* storing.
- Expected: **O(n) time, O(n) space** (brute force O(n²) / O(1)).

### 4 · Valid Palindrome
*Ignoring case and non-alphanumeric characters, is the string a palindrome?* Edge cases: `""`, only punctuation, mixed case.
- Hint 1: you only care about letters and digits.
- Hint 2: compare from both ends moving inward.
- Expected: **O(n) time**, O(n) space if you build a cleaned list (O(1) if you skip characters with two pointers).

### 5 · Move Zeroes
*Move all zeros to the end in place, keeping the order of non-zero values.* Edge cases: no zeros, all zeros, `[0]`.
- Hint 1: don't remove items one at a time.
- Hint 2: keep a `write` index for the next non-zero.
- Expected: **O(n) time, O(1) space**.

### Reference solutions: compare *after* you have attempted each
```python
import random
from collections import Counter

def contains_duplicate(nums):
    seen = set()
    for x in nums:
        if x in seen:
            return True
        seen.add(x)
    return False

def is_anagram(s, t):
    return len(s) == len(t) and Counter(s) == Counter(t)

def two_sum(nums, target):
    seen = {}
    for i, v in enumerate(nums):
        if target - v in seen:
            return [seen[target - v], i]
        seen[v] = i
    return []

def is_palindrome(s):
    i, j = 0, len(s) - 1
    while i < j:
        while i < j and not s[i].isalnum():
            i += 1
        while i < j and not s[j].isalnum():
            j -= 1
        if s[i].lower() != s[j].lower():
            return False
        i += 1
        j -= 1
    return True

def move_zeroes(a):
    write = 0
    for read in range(len(a)):
        if a[read] != 0:
            a[write], a[read] = a[read], a[write]
            write += 1
    return a

# edge cases listed above
assert contains_duplicate([1, 2, 3, 1]) and not contains_duplicate([]) and not contains_duplicate([7]) and contains_duplicate([4, 4])
assert is_anagram("anagram", "nagaram") and not is_anagram("rat", "car") and is_anagram("", "") and not is_anagram("a", "ab")
assert two_sum([2, 7, 11, 15], 9) == [0, 1] and two_sum([3, 3], 6) == [0, 1] and two_sum([-1, -2, -3, -4, -5], -8) == [2, 4]
assert is_palindrome("A man, a plan, a canal: Panama") and not is_palindrome("race a car") and is_palindrome("") and is_palindrome(".,")
assert move_zeroes([0, 1, 0, 3, 12]) == [1, 3, 12, 0, 0] and move_zeroes([0]) == [0] and move_zeroes([1, 2]) == [1, 2] and move_zeroes([0, 0]) == [0, 0]

# the independent-solve habit: stress-test your fast solution against an obviously-correct slow one
def brute_duplicate(nums):
    return any(nums[i] == nums[j] for i in range(len(nums)) for j in range(i + 1, len(nums)))

def brute_two_sum_exists(nums, target):
    return any(nums[i] + nums[j] == target for i in range(len(nums)) for j in range(i + 1, len(nums)))

rng = random.Random(7)
for _ in range(300):
    nums = [rng.randint(-5, 5) for _ in range(rng.randint(0, 8))]
    assert contains_duplicate(nums) == brute_duplicate(nums)
    target = rng.randint(-8, 8)
    found = two_sum(nums, target)
    assert bool(found) == brute_two_sum_exists(nums, target)
    if found:
        i, j = found
        assert i != j and nums[i] + nums[j] == target
```

## Edge cases and common mistakes
- **Peeking too early.** The learning is in the struggle; an unearned solve earns no XP and teaches little.
- **Skipping your own tests.** Write the edge cases *first*; most failed attempts fail on `[]`, one element or duplicates.
- **Saying "O(n)" without space.** Always state both.
- **Two Sum: using the same element twice**. Check before inserting.
- **Palindrome: forgetting case and punctuation rules**; clarify the spec first.
- **Move Zeroes: returning a new list** when the problem says in place.

## Practice
- Solve all five without hints and log each in Orbit with approach + complexity. Target: at least three independent, per your Day 6 task ("solve 3–5").
- For each problem, write one *different* correct solution (e.g. sorting for duplicates) and compare complexities in a comment.
- Redo any problem you needed a hint for, 24 hours later, from a blank file. Then log it again if it becomes independent.
- Stretch (optional): *Best Time to Buy and Sell Stock* (single pass, track the minimum so far).

## Recall check
**Q:** What are the time and space complexities of the hash-set solution to Contains Duplicate?
**A:** O(n) time and O(n) space.

**Q:** Why does Two Sum check the map before inserting the current element?
**A:** So an element can't pair with itself (e.g. `[3]` with target 6).

**Q:** How does Move Zeroes achieve O(1) extra space?
**A:** It rearranges in place with a read/write pointer, swapping non-zero values forward. No second list.

**Q:** When should a solve be logged as "assisted" in Orbit?
**A:** Whenever you used a hint, looked at a solution or copied code. XP is only for independent solves.
