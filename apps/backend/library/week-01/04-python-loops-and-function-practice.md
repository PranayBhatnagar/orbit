---
id: w01-python-loops-functions-practice
title: Python loops and functions. Practice patterns
week: 1
days: [2]
covers: ["2.2"]
topics: ["Language fundamentals: variables, types, operators, conditionals, loops, functions"]
minutes: 40
summary: for/while, range, enumerate, early return and the accumulator pattern. The building blocks of nearly every DSA solution.
---

## Why this matters
Almost every array and string problem reduces to a handful of loop shapes. Writing them fluently: without off-by-one errors: frees your attention for the actual algorithm.

## Core ideas
**`for` iterates over things, `while` repeats until a condition changes.** Prefer `for` whenever you know what you are iterating over.

**Loop tools**
- `range(stop)`, `range(start, stop)`, `range(start, stop, step)`: `stop` is *exclusive*. `range(5, 0, -1)` counts down.
- `enumerate(seq)` gives `(index, value)` pairs: use it instead of `range(len(seq))` when you need both.
- `zip(a, b)` walks two sequences together (stops at the shorter).
- `break` leaves the loop, `continue` skips to the next iteration, and a loop's `else` runs only if no `break` happened.

**The accumulator pattern.** Start with a neutral value (`0`, `[]`, `None`), update it in the loop, return it after.

**Early return.** If the answer is known mid-loop, return immediately; return the "not found" value only after the loop.

**Test-as-you-write.** For each function, write the empty case, the one-element case and one typical case *first*.

## Worked examples
```python
def sum_to(n):
    total = 0                           # accumulator
    for i in range(1, n + 1):           # stop is exclusive, so n + 1
        total += i
    return total
assert sum_to(100) == 5050 and sum_to(0) == 0

def my_max(nums):
    if not nums:
        raise ValueError("empty input has no maximum")
    best = nums[0]
    for v in nums[1:]:
        if v > best:
            best = v
    return best
assert my_max([3, 9, 2]) == 9 and my_max([-5, -2, -9]) == -2

def count_vowels(s):
    return sum(1 for ch in s.lower() if ch in "aeiou")
assert count_vowels("Orbit Upskill") == 4

def first_negative_index(nums):
    for i, v in enumerate(nums):
        if v < 0:
            return i                    # early return
    return -1                           # only after the loop
assert first_negative_index([4, 5, -1, -2]) == 2 and first_negative_index([1, 2]) == -1
```

```python
def is_prime(n):
    if n < 2:
        return False
    for d in range(2, int(n ** 0.5) + 1):   # only need to test up to sqrt(n)
        if n % d == 0:
            return False
    return True
assert [p for p in range(20) if is_prime(p)] == [2, 3, 5, 7, 11, 13, 17, 19]

def fizzbuzz(n):
    out = []
    for i in range(1, n + 1):
        out.append("FizzBuzz" if i % 15 == 0 else "Fizz" if i % 3 == 0 else "Buzz" if i % 5 == 0 else str(i))
    return out
assert fizzbuzz(5) == ["1", "2", "Fizz", "4", "Buzz"] and fizzbuzz(15)[-1] == "FizzBuzz"

# while: repeat until a condition changes (the Collatz sequence from 27 takes 111 steps)
n, steps = 27, 0
while n != 1:
    n = n // 2 if n % 2 == 0 else 3 * n + 1
    steps += 1
assert steps == 111

# for-else: the else runs only when the loop was NOT broken
for d in range(2, 7):
    if 7 % d == 0:
        break
else:
    no_divisor_found = True
assert no_divisor_found is True
```

## Edge cases and common mistakes
- **Off-by-one with `range`.** `range(n)` is `0 … n-1`. To include `n`, use `range(n + 1)`.
- **Modifying a list while looping over it.** Elements get skipped. Loop over a copy or build a new list.
- **`while` that never ends.** Make sure something in the body moves the condition toward false.
- **Returning inside the loop for the "not found" case.** The "not found" return belongs *after* the loop.
- **Shadowing built-ins** (`list`, `sum`, `max`, `str` as variable names) breaks later code in confusing ways.

## Practice
- Write from scratch, with asserts: `sum_digits(n)`, `count_char(s, ch)`, `second_smallest(nums)`, `is_sorted(nums)`.
- Write `my_max` three ways: index loop, `for v in nums`, and `enumerate`. Which reads best?
- Print a right triangle of `*` with n rows; then a countdown using `range` with a negative step.
- Convert one `for` loop to an equivalent `while` loop to feel the difference.

## Recall check
**Q:** What does `range(2, 10, 3)` produce?
**A:** `2, 5, 8`: start 2, step 3, stop (10) excluded.

**Q:** When does a `for … else` block run?
**A:** Only if the loop finished without hitting `break`.

**Q:** Why return the "not found" value after the loop rather than inside it?
**A:** Inside the loop it would trigger on the first non-matching item, before the rest were checked.
