---
id: w01-arrays-traversal-indexing
title: Arrays and lists: traversal and indexing
week: 1
days: [2]
covers: ["2.0"]
topics: ["Array/list operations, traversal, indexing", "Minimum/maximum; duplicate detection", "Reverse, rotate, sort, custom comparator/key"]
minutes: 45
summary: How a Python list is laid out, how to index it safely, and the traversal patterns behind most array problems.
---

## Why this matters
Arrays are the first and most common data structure in interviews, and string problems are array problems in disguise. Fast, bug-free traversal: including the boundaries: is the foundation for hashing, two pointers, sliding window and binary search in the coming weeks.

## Core ideas
**A Python `list` is a dynamic array**: a contiguous block of references. That layout is why `lst[i]` is O(1) (compute the address directly) and why inserting at the front is O(n) (everything must shift).

**Indexing.** Valid indexes are `0 … len-1`, and negatives count from the end (`-1` is the last element). Anything outside raises `IndexError`: but *slices* never raise.

**Traversal patterns you must be able to write blind**
1. **For-each:** `for v in a:`: when you only need values.
2. **Index loop:** `for i in range(len(a)):`: when you need positions or neighbours (`a[i]`, `a[i+1]`).
3. **Enumerate:** `for i, v in enumerate(a):`: both, without `range(len(a))`.
4. **Reverse:** `for i in range(len(a) - 1, -1, -1):` or `for v in reversed(a):`.
5. **Two indexes** moving toward each other (`i, j = 0, len(a)-1`): the seed of the two-pointer technique.
6. **Single pass with running state:** best-so-far, running total, previous value.

**One pass is usually enough.** If you find yourself scanning twice to get min then max, ask whether one loop can track both.

**Boundaries are where bugs live.** For every loop ask: what happens for `[]`, for one element, and at the last index?

## Worked examples
```python
nums = [4, 8, 15, 16, 23, 42]
assert nums[0] == 4 and nums[-1] == 42 and nums[len(nums) - 1] == 42
assert nums[2:4] == [15, 16] and nums[10:] == []         # slices never raise
try:
    nums[len(nums)]                                       # one past the end
    raise SystemExit("expected IndexError")
except IndexError:
    pass

def second_largest(nums):
    first = second = None
    for v in nums:                                        # single pass, O(n) time, O(1) space
        if first is None or v > first:
            first, second = v, first
        elif v != first and (second is None or v > second):
            second = v
    return second
assert second_largest([4, 8, 15, 16, 23, 42]) == 23
assert second_largest([5, 5, 5]) is None and second_largest([9, 1]) == 1

def reverse_in_place(a):
    i, j = 0, len(a) - 1                                  # two indexes moving inward
    while i < j:
        a[i], a[j] = a[j], a[i]
        i += 1
        j -= 1
    return a
assert reverse_in_place([1, 2, 3, 4, 5]) == [5, 4, 3, 2, 1] and reverse_in_place([]) == []

def running_sum(a):
    out, total = [], 0
    for v in a:
        total += v
        out.append(total)
    return out
assert running_sum([1, 2, 3, 4]) == [1, 3, 6, 10]
```

A first (slow) duplicate detector: correct, but note the complexity so you can beat it on Day 5:

```python
def has_duplicate_bruteforce(a):
    for i in range(len(a)):
        for j in range(i + 1, len(a)):                    # O(n^2) pairs
            if a[i] == a[j]:
                return True
    return False
assert has_duplicate_bruteforce([1, 2, 3, 1]) and not has_duplicate_bruteforce([1, 2, 3])

def is_sorted(a):
    return all(a[i] <= a[i + 1] for i in range(len(a) - 1))   # note the len-1 bound
assert is_sorted([]) and is_sorted([1, 1, 2]) and not is_sorted([2, 1])

# custom sort keys: sort by length, then alphabetically
words = ["pear", "fig", "apple", "kiwi"]
assert sorted(words, key=lambda w: (len(w), w)) == ["fig", "kiwi", "pear", "apple"]
```

## Edge cases and common mistakes
- **Off-by-one on neighbour access.** `a[i + 1]` needs `i` to stop at `len(a) - 2`, i.e. `range(len(a) - 1)`.
- **Empty list.** `a[0]` raises `IndexError`; `max([])` raises `ValueError`. Decide the behaviour first.
- **Using the value as an index.** `a[v]` when you meant `a[i]`: a classic slip in loops over values.
- **Assuming a list is sorted** when the problem never said so.
- **Duplicates in "second largest".** `[5, 5, 5]` has no second *distinct* largest.

## Practice
- Solve independently and log approach + complexity in Orbit: find max, second largest, reverse in place, running sum, check if sorted.
- Problem set: *Running Sum of 1d Array*, *Contains Duplicate* (brute force first), *Check if Array Is Sorted*.
- Write the same "find the index of the minimum" using all three loop styles.
- For each solution, list the three edge inputs you tested: empty, single element, and a duplicate-heavy case.

## Recall check
**Q:** Why is `lst[i]` O(1) while `lst.insert(0, x)` is O(n)?
**A:** A list is a contiguous array, so an index maps directly to a memory address; inserting at the front requires shifting every existing element one slot.

**Q:** What range of indexes is valid for a list of length n, and what happens outside it?
**A:** `0 … n-1` (or `-n … -1`). Outside raises `IndexError`; slices clamp instead of raising.

**Q:** Why does `is_sorted` loop to `len(a) - 1`?
**A:** It compares `a[i]` with `a[i + 1]`; looping to `len(a)` would read past the end.
