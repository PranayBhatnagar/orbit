---
id: w01-hash-maps-sets
title: Hash maps and sets. Duplicates and anagrams
week: 1
days: [5]
covers: ["5.0"]
topics: ["Frequency counting; hash maps and hash sets", "Anagrams and character-frequency problems", "Minimum/maximum; duplicate detection"]
minutes: 50
summary: How hash tables give O(1) lookups on average, and how to use sets and dicts to turn quadratic brute force into linear solutions.
---

## Why this matters
The jump from O(n²) to O(n) in most array problems is a hash map or hash set. Two Sum, Contains Duplicate, Valid Anagram and Group Anagrams are the four problems that teach the trade: **spend O(n) memory to buy O(1) lookups**.

## Core ideas
**How a hash table works (conceptually).** A hash function turns a key into an integer; that integer picks a *bucket*. Lookup, insert and delete jump straight to the bucket: **O(1) on average**. Two keys landing in the same bucket is a *collision*; the table handles it, but if many keys collide, operations degrade toward **O(n)** in the worst case. A good table also resizes as it fills (load factor).

**Hashable keys.** Keys must be hashable. In practice immutable: `int`, `str`, `tuple` of hashables. Lists, dicts and sets cannot be keys.

**dict vs set.** A `dict` maps key → value; a `set` stores only keys (membership, uniqueness). Set algebra: `a & b` (intersection), `a | b` (union), `a - b` (difference).

**Patterns**
1. **Seen-set (duplicates):** scan once; if `x in seen` → duplicate; else add. O(n) time, O(n) space.
2. **Complement lookup (Two Sum):** for each `v`, check whether `target − v` was already seen; store `v → index`.
3. **Canonical key (grouping):** map every item to a key that is identical for "equivalent" items: e.g. `"".join(sorted(word))` for anagrams: and group by it.
4. **Count-and-compare (anagram check):** equal `Counter`s ⇔ anagrams.

**Trade-off table**

| Duplicate check | Time | Extra space |
|---|---|---|
| Nested loops | O(n²) | O(1) |
| Sort, compare neighbours | O(n log n) | O(1) or O(n) |
| Hash set | O(n) | O(n) |

## Worked examples
```python
from collections import Counter

def has_duplicate(nums):
    seen = set()
    for x in nums:
        if x in seen:                 # O(1) average
            return True
        seen.add(x)
    return False
assert has_duplicate([1, 2, 3, 1]) and not has_duplicate([1, 2, 3, 4]) and not has_duplicate([])
assert len(set([1, 2, 2, 3])) != len([1, 2, 2, 3])        # one-liner alternative

def is_anagram(s, t):
    return len(s) == len(t) and Counter(s) == Counter(t)   # O(n) time, O(k) space
assert is_anagram("anagram", "nagaram") and not is_anagram("rat", "car") and not is_anagram("a", "ab")

def group_anagrams(words):
    groups = {}
    for w in words:
        groups.setdefault("".join(sorted(w)), []).append(w)   # canonical key
    return list(groups.values())
res = group_anagrams(["eat", "tea", "tan", "ate", "nat", "bat"])
assert sorted(sorted(g) for g in res) == [["ate", "eat", "tea"], ["bat"], ["nat", "tan"]]

def two_sum(nums, target):
    index = {}                                              # value -> its index
    for i, v in enumerate(nums):
        need = target - v
        if need in index:
            return [index[need], i]
        index[v] = i                                        # insert AFTER checking: avoids using one element twice
    return []
assert two_sum([2, 7, 11, 15], 9) == [0, 1] and two_sum([3, 3], 6) == [0, 1] and two_sum([1, 2], 10) == []
```

Sets, dict lookups, hashability. And what a terrible hash does:

```python
assert {1, 2, 3} & {2, 3, 4} == {2, 3} and {1, 2} | {2, 3} == {1, 2, 3} and {1, 2, 3} - {2} == {1, 3}

d = {}
d["k"] = 1
assert "k" in d and d.get("missing") is None and d.get("missing", 0) == 0
assert {(1, 2): "tuples are fine keys"}[(1, 2)] == "tuples are fine keys"
try:
    {[1, 2]: "lists are not"}
    raise SystemExit("expected TypeError")
except TypeError:
    pass

class Bad:                                   # every instance lands in the same bucket
    def __init__(self, v):
        self.v = v
    def __hash__(self):
        return 1
    def __eq__(self, other):
        return self.v == other.v

s = {Bad(i) for i in range(50)}
assert len(s) == 50                          # still correct, but each insert/lookup now scans a chain: O(n)
```

## Edge cases and common mistakes
- **Inserting before checking** in Two Sum (`[3]`, target 6 would "find" itself). Check, then insert.
- **Using a list as the "seen" container**: `x in list` is O(n), silently turning O(n) into O(n²).
- **Claiming O(1) worst case.** It is O(1) *average*; worst case is O(n).
- **Unhashable keys.** Convert lists to tuples (`tuple(sorted(w))`) before using them as keys.
- **Case/whitespace in anagrams.** Clarify whether `"Listen"` and `"Silent"` match.
- **Relying on set ordering.** Sets are unordered; sort or use a list if order matters.

## Practice
- Problem set: *Contains Duplicate*, *Valid Anagram*, *Two Sum*, *Group Anagrams*, *Intersection of Two Arrays*.
- Solve Contains Duplicate three ways (nested loops, sort, set) and fill in the trade-off table with measured *step counts*.
- Explain, out loud, why Two Sum inserts into the map *after* the lookup.
- Implement an anagram check with a 26-element array and compare its space complexity to `Counter`.

## Recall check
**Q:** Why are hash lookups O(1) on average but O(n) in the worst case?
**A:** A good hash spreads keys across buckets so each lookup touches few items; if many keys collide into one bucket, a lookup must scan that whole chain.

**Q:** What makes a value usable as a dict key?
**A:** It must be hashable. Effectively immutable (int, str, tuple of hashables), not a list/dict/set.

**Q:** How does the sorted-word key make Group Anagrams work?
**A:** All anagrams sort to the same string, so that string is an identical key for every word in a group.

**Q:** What do you trade to get O(n) duplicate detection, compared with nested loops?
**A:** O(n) extra memory for the set, in exchange for time dropping from O(n²) to O(n).
