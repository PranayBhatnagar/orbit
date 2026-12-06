---
id: w01-in-place-insert-delete
title: In-place operations: insert, delete and shifting
week: 1
days: [3]
covers: ["3.0"]
topics: ["In-place updates; insert/delete and shifting costs", "Array/list operations, traversal, indexing"]
minutes: 45
summary: What insert/delete really cost in an array, and the read/write-pointer technique for editing a list in place.
---

## Why this matters
"Do it in place" and "O(1) extra space" appear in a huge share of array questions. They are really asking whether you understand that an array is contiguous, so changing the middle means moving everything after it. And whether you can avoid that cost with a smarter pass.

## Core ideas
**Why shifting costs O(n).** Inserting at index `i` moves the `n − i` elements after it one slot right; deleting at `i` moves them one slot left. Worst case (front of the list) is O(n); at the *end* it is O(1).

| Operation | Cost |
|---|---|
| `append(x)` / `pop()` (end) | O(1) amortized / O(1) |
| `insert(i, x)` / `pop(i)` / `del a[i]` | O(n − i) → O(n) |
| `remove(x)` | O(n): search *and* shift |

**In place** means the result lives in the same list using O(1) extra memory (a few variables), not a new list.

**Read/write pointers.** The cleanest in-place technique: one pointer `read` scans every element; another `write` marks where the next kept element goes. Elements you keep are copied to `write`; the rest are skipped. One pass, O(n) time, O(1) space: and no repeated shifting.

**Need fast removal at the front?** Use `collections.deque` (O(1) at both ends) instead of a list.

## Worked examples
Implement insert and delete by hand and count the shifts, so the cost is visible:

```python
def insert_at(a, i, value):
    a.append(None)                       # grow by one slot
    shifts = 0
    for k in range(len(a) - 1, i, -1):   # move the tail right, last element first
        a[k] = a[k - 1]
        shifts += 1
    a[i] = value
    return shifts

data = [10, 20, 30, 40]
assert insert_at(data, 1, 15) == 3 and data == [10, 15, 20, 30, 40]
assert insert_at(data, len(data), 99) == 0 and data[-1] == 99    # at the end: no shifting

def delete_at(a, i):
    shifts = 0
    for k in range(i, len(a) - 1):       # move the tail left, first element first
        a[k] = a[k + 1]
        shifts += 1
    a.pop()
    return shifts

d = [1, 2, 3, 4, 5]
assert delete_at(d, 0) == 4 and d == [2, 3, 4, 5]               # front: worst case
assert delete_at(d, 3) == 0 and d == [2, 3, 4]                  # end: free
```

The read/write pointer pattern. Remove a value in one pass, no shifting per removal:

```python
def remove_value(a, val):
    write = 0
    for read in range(len(a)):
        if a[read] != val:
            a[write] = a[read]            # keep it
            write += 1
    del a[write:]                          # trim the leftover tail
    return write                           # new length

arr = [3, 2, 2, 3, 4]
assert remove_value(arr, 3) == 3 and arr == [2, 2, 4]

def move_zeroes(a):
    write = 0
    for read in range(len(a)):
        if a[read] != 0:
            a[write], a[read] = a[read], a[write]   # swap keeps relative order of non-zeros
            write += 1
    return a
assert move_zeroes([0, 1, 0, 3, 12]) == [1, 3, 12, 0, 0]

from collections import deque
q = deque([1, 2, 3])
q.appendleft(0)
assert q.popleft() == 0 and list(q) == [1, 2, 3]                # O(1) at both ends
```

## Edge cases and common mistakes
- **Deleting inside a `for` loop.** `for x in a: if bad(x): a.remove(x)` skips elements and is O(n²). Use read/write pointers or build a new list.
- **`insert(0, x)` in a loop** to build a list. O(n²) overall. Append, then reverse once.
- **Forgetting to trim.** After compacting kept elements to the front, the tail still holds stale values until you `del a[write:]`.
- **Swapping with itself** is harmless (`a[w], a[r] = a[r], a[w]` when `w == r`), but be aware it happens.
- **Claiming O(1) space while copying the list.** Slicing `a[:]` or `list(a)` is O(n) extra space.

## Practice
- Implement `insert_at` / `delete_at` from memory and print the number of shifts for front, middle and end.
- Problem set: *Move Zeroes*, *Remove Element*, *Remove Duplicates from Sorted Array* (read/write pointers).
- Rewrite `remove_value` using a list comprehension and state the difference in space complexity.
- Explain to yourself why `pop(0)` in a loop is quadratic, then fix it with `deque`.

## Recall check
**Q:** What is the cost of inserting at the front of a Python list and why?
**A:** O(n): every existing element has to shift one position right to make room.

**Q:** In the read/write pointer technique, what do the two pointers mean?
**A:** `read` scans every element; `write` is the position where the next element to keep is stored.

**Q:** What data structure gives O(1) removal from the front?
**A:** `collections.deque` (`popleft`).
