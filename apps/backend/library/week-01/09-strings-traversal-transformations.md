---
id: w01-strings-traversal
title: Strings: traversal and transformations
week: 1
days: [4]
covers: ["4.0"]
topics: ["Array/list operations, traversal, indexing", "Python built-in types and data structures"]
minutes: 45
summary: Strings as immutable sequences of characters. Indexing, the methods that matter, building strings efficiently, and classic transformations.
---

## Why this matters
String problems are array problems with extra rules: strings are **immutable**, characters have numeric codes, and the standard library gives you powerful methods. Palindromes, anagrams, compression and parsing all start here.

## Core ideas
**A string is an immutable sequence of characters.** Indexing, slicing and iteration work exactly like lists, but you can never assign into a string. Every "modification" builds a new string.

**Methods to know cold**
- Case/space: `lower()`, `upper()`, `strip()`, `isalnum()`, `isdigit()`, `isalpha()`
- Split/join: `s.split(sep)` → list; `sep.join(list)` → string
- Search: `find(sub)` (returns −1 if absent; `index` raises), `startswith`, `endswith`, `count(sub)` (non-overlapping), `replace(a, b)`
- Characters ↔ numbers: `ord("a") == 97`, `chr(98) == "b"`. Lowercase letters map to `ord(ch) - ord("a")` in `0…25`: the basis of fixed-size count arrays.

**Building strings efficiently.** Appending in a loop with `+=` can degrade to O(n²) because each step may copy. Collect pieces in a list and `"".join(parts)` once: O(n).

**Palindrome-style checks** use two indexes moving inward over the cleaned characters.

**Unicode.** `len()` counts code points, not what the eye sees: `"é"` (one code point) and `"é"` (e + combining accent) look identical but have different lengths. For interviews assume ASCII unless told otherwise, but know the caveat.

## Worked examples
```python
s = "Orbit"
assert s[0] == "O" and s[-1] == "t" and s[1:3] == "rb" and len(s) == 5
assert [ch for ch in s] == list(s) == ["O", "r", "b", "i", "t"]
assert ord("a") == 97 and chr(98) == "b" and ord("z") - ord("a") == 25

assert "  hi  ".strip() == "hi" and "a,b,c".split(",") == ["a", "b", "c"] and "-".join(["a", "b"]) == "a-b"
assert "banana".find("na") == 2 and "banana".find("x") == -1 and "abc".startswith("ab")
assert "banana".replace("a", "o") == "bonono" and "banana".count("an") == 2   # non-overlapping

def reverse_string(s):
    return "".join(reversed(s))
assert reverse_string("abc") == "cba" and reverse_string("") == ""

def is_palindrome(s):
    cleaned = [ch.lower() for ch in s if ch.isalnum()]      # ignore punctuation and case
    i, j = 0, len(cleaned) - 1
    while i < j:
        if cleaned[i] != cleaned[j]:
            return False
        i += 1
        j -= 1
    return True
assert is_palindrome("A man, a plan, a canal: Panama") and not is_palindrome("race a car") and is_palindrome("")
```

```python
def caesar(s, k):
    out = []
    for ch in s:
        if "a" <= ch <= "z":
            out.append(chr((ord(ch) - 97 + k) % 26 + 97))
        elif "A" <= ch <= "Z":
            out.append(chr((ord(ch) - 65 + k) % 26 + 65))
        else:
            out.append(ch)                                  # leave spaces/punctuation alone
    return "".join(out)                                     # join once: O(n)
assert caesar("abc xyz", 3) == "def abc"
assert caesar(caesar("Hello, World!", 5), -5) == "Hello, World!"

def compress(s):                                            # "aaabcc" -> "a3bc2"
    if not s:
        return ""
    parts, run = [], 1
    for i in range(1, len(s) + 1):
        if i < len(s) and s[i] == s[i - 1]:
            run += 1
        else:
            parts.append(s[i - 1] + (str(run) if run > 1 else ""))
            run = 1
    return "".join(parts)
assert compress("aaabcc") == "a3bc2" and compress("") == "" and compress("abc") == "abc"

assert len("é") == 1 and len("é") == 2                  # same glyph, different lengths
assert "".join(["x"] * 3) == "xxx"
```

## Edge cases and common mistakes
- **Trying `s[0] = "x"`**: raises `TypeError`. Build a new string or work on `list(s)` and join back.
- **Empty string.** `s[0]` raises; `s[:1]` and loops are safe. Always test `""`.
- **`find` returning −1** is truthy. Write `if s.find(x) != -1`, or just use `x in s`.
- **Case and punctuation** in palindrome/anagram problems: read whether to ignore them.
- **`+=` in a loop** for large inputs. Prefer a list and `join`.
- **Mixing `split()` and `split(" ")`.** The first collapses runs of whitespace; the second does not.

## Practice
- Problem set: *Reverse String*, *Valid Palindrome*, *First Unique Character in a String*, *Ransom Note*, *Length of Last Word*.
- Implement `reverse_words("the sky is blue") -> "blue is sky the"` and state complexity.
- Write `is_rotation(a, b)` using `a + a` and `in`: then explain its complexity honestly.
- For every solution test: `""`, a single character, and a string with spaces/punctuation.

## Recall check
**Q:** Why can't you modify a string in place, and what do you do instead?
**A:** Strings are immutable. Build a new string (preferably collecting pieces in a list and using `"".join`) or convert to a list of characters, edit, and join.

**Q:** What does `ord(ch) - ord("a")` give you?
**A:** The 0–25 position of a lowercase letter, used to index a 26-element count array.

**Q:** Why is `"".join(parts)` preferred over repeated `+=`?
**A:** `join` allocates once and is O(n); repeated concatenation may copy the growing string each time, trending toward O(n²).
