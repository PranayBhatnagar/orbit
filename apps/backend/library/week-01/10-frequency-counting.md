---
id: w01-frequency-counting
title: Frequency counting with dicts and Counter
week: 1
days: [4, 5]
covers: ["4.1"]
topics: ["Frequency counting; hash maps and hash sets"]
minutes: 40
summary: The single most reusable pattern in array and string problems. Count occurrences in one pass, then answer questions from the counts.
---

## Why this matters
"How many times does each item appear?" is the hidden core of dozens of problems: anagrams, first unique character, majority element, top-K, "can I build this from those?" Counting turns an O(n²) comparison into an O(n) pass.

## Core ideas
**The pattern.** One pass builds a mapping `item → count`; then you query the map. Time O(n), space O(k) where k is the number of *distinct* items.

**Three ways to count in Python**
1. Plain dict with `get`: `counts[x] = counts.get(x, 0) + 1`
2. `collections.defaultdict(int)`: `counts[x] += 1` (missing keys start at 0)
3. `collections.Counter(iterable)`: counts in one call; `c[x]` is 0 for absent keys; `c.most_common(k)` returns the top-k.

**When the alphabet is small and fixed** (e.g., lowercase letters), a 26-element list indexed by `ord(ch) - ord("a")` is faster and uses O(1) space (26 is a constant).

**Comparing multisets.** Two collections have the same elements with the same multiplicities iff their `Counter`s are equal: the engine behind anagram checks.

**Dict order.** Since Python 3.7 dicts preserve insertion order; that is why "first unique character" can be answered by scanning the string again and looking up each count.

## Worked examples
```python
from collections import Counter, defaultdict

def freq_manual(items):
    counts = {}
    for x in items:
        counts[x] = counts.get(x, 0) + 1
    return counts

def freq_default(items):
    counts = defaultdict(int)
    for x in items:
        counts[x] += 1
    return dict(counts)

assert freq_manual("banana") == {"b": 1, "a": 3, "n": 2}
assert freq_default("banana") == freq_manual("banana") == dict(Counter("banana"))

c = Counter("mississippi")
assert c["s"] == 4 and c["z"] == 0 and c.most_common(2) == [("i", 4), ("s", 4)]
```

Using counts to answer questions:

```python
from collections import Counter

def first_unique_char(s):
    counts = Counter(s)                       # pass 1: count
    for i, ch in enumerate(s):                # pass 2: first char whose count is 1
        if counts[ch] == 1:
            return i
    return -1
assert first_unique_char("leetcode") == 0
assert first_unique_char("loveleetcode") == 2
assert first_unique_char("aabb") == -1

def majority_element(nums):
    counts = Counter(nums)
    return max(counts, key=counts.get)
assert majority_element([2, 2, 1, 1, 1, 2, 2]) == 2

def letter_counts_array(s):                   # O(1) extra space: the alphabet is fixed at 26
    counts = [0] * 26
    for ch in s:
        counts[ord(ch) - ord("a")] += 1
    return counts
assert letter_counts_array("abca")[:3] == [2, 1, 1] and sum(letter_counts_array("hello")) == 5

def same_counts(a, b):
    return Counter(a) == Counter(b)
assert same_counts("listen", "silent") and not same_counts("a", "aa")
```

## Edge cases and common mistakes
- **`KeyError` from `counts[x] += 1` on a plain dict.** Use `get`, `defaultdict`, or `Counter`.
- **Mutating a dict while iterating it**. Raises `RuntimeError`. Iterate over `list(d)` if you must delete.
- **Space complexity is O(k), not O(1)**, unless the alphabet is a fixed constant. Say which.
- **Assuming `most_common` breaks ties in some meaningful way.** Ties come out in first-seen order; do not rely on it for correctness.
- **Counting the wrong thing.** Re-read: occurrences of items, or distinct items?

## Practice
- Problem set: *First Unique Character in a String*, *Majority Element*, *Single Number* (count first, then think about XOR), *Ransom Note*.
- Implement `most_frequent(nums)` without `Counter`, then with it. Compare readability.
- Write `can_construct(ransom, magazine)` using `Counter` subtraction semantics (or two arrays).
- State the time and space for each, distinguishing O(k) from O(1).

## Recall check
**Q:** What is the time and space complexity of building a frequency map of n items with k distinct values?
**A:** O(n) time and O(k) space.

**Q:** Why does `Counter("abc")["z"]` not raise an error?
**A:** `Counter` returns 0 for missing keys instead of raising `KeyError`.

**Q:** When is the 26-element array better than a dict, and what is its space complexity?
**A:** When the alphabet is small and fixed (lowercase letters); it is O(1) extra space since 26 is constant, and it avoids hashing overhead.
