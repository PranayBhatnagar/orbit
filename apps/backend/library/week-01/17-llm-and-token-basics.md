---
id: w01-llm-token-basics
title: LLM and token basics
week: 1
days: [1]
covers: ["1.5"]
topics: ["Tokens and tokenizer behavior", "Context window and context budgeting"]
minutes: 40
summary: What a large language model actually does, what a token is, and why tokens (not words) drive cost, speed and limits.
---

## Why this matters
Tracks 3 and 5 of your plan. RAG, agents, evaluation: are all about using LLMs well. Almost every practical LLM problem (cost, truncated answers, "the model forgot", slow responses) traces back to tokens and the context window. Get the mental model right on Day 1.

## Core ideas
**What an LLM does.** A large language model is trained to predict the **next token** given all previous tokens. Generating text is just repeating that step: predict a token, append it, predict again. It does not "look things up": it produces statistically likely continuations, which is why it can sound confident and be wrong (**hallucination**).

**What a token is.** The model does not read characters or words; a **tokenizer** splits text into *tokens*. Frequent chunks such as whole words, word pieces, punctuation or bytes. English prose averages very roughly **¾ of a word (about 4 characters) per token**, but this varies a lot: code, numbers, non-English text and rare words usually cost more tokens. **Different models use different tokenizers**, so token counts are not portable; use the provider's counter for exact numbers.

**Context window.** The maximum number of tokens the model can consider at once. **input and output combined**. Everything you send (system prompt, history, retrieved documents, your question) plus the answer it writes must fit.

**Statelessness.** An API call has no memory. A "conversation" is you resending the history every turn, so input tokens grow turn after turn.

**Why tokens matter**
- **Cost:** providers bill per input and output token (output usually costs more).
- **Latency:** output tokens are generated one at a time, so longer answers take longer.
- **Limits:** exceed the window and you get an error or silent truncation; also, very long contexts can degrade accuracy.

**Practical limits to remember:** knowledge has a training cutoff; outputs are non-deterministic (sampling); the model can follow instructions hidden in the text you give it (prompt injection: covered later).

## Worked examples
A toy tokenizer and budget maths (illustrative only: real tokenizers differ):

```python
import re

def toy_tokens(text):
    # words and punctuation as separate tokens: a crude stand-in for a real tokenizer
    return re.findall(r"\w+|[^\w\s]", text)
assert toy_tokens("Hello, Orbit!") == ["Hello", ",", "Orbit", "!"]

def estimate_tokens(text):
    # rule of thumb for English prose, NOT an exact count
    return max(1, round(len(text) / 4))
assert estimate_tokens("a" * 400) == 100

def fits(prompt_tokens, max_output_tokens, context_window):
    return prompt_tokens + max_output_tokens <= context_window       # input AND output share the window
assert fits(7000, 1000, 8192) and not fits(7500, 1000, 8192)
```

Why long chats get expensive. The history is resent every turn:

```python
def estimate_tokens(text):
    return max(1, round(len(text) / 4))

history, input_tokens_per_turn = [], []
for _ in range(4):
    history.append("hi" * 50)                  # the user's message (about 25 tokens)
    input_tokens_per_turn.append(sum(estimate_tokens(m) for m in history))
    history.append("reply" * 50)               # the model's answer joins the history (about 62 tokens)
assert input_tokens_per_turn == [25, 112, 199, 286]         # grows every turn
assert input_tokens_per_turn[-1] > 10 * input_tokens_per_turn[0]
```

## Edge cases and common mistakes
- **Thinking in words.** A 1,000-word prompt may be 1,300+ tokens; code and non-English can be 2–3× worse.
- **Forgetting output tokens** when checking the window. Leave room for the answer.
- **Assuming the model remembers earlier calls.** It doesn't; you must resend context.
- **Comparing token counts across providers.** Tokenizers differ.
- **Trusting fluent output as fact.** Fluency is not accuracy.

## Practice
- Explain to yourself, in three sentences, what happens when you press "send" in a chat with an LLM.
- Estimate the tokens in this lesson using `len(text) / 4`, then (if you have an API key) compare with the provider's token counter and note the error.
- Compute: a 6,000-token prompt with `max_tokens=1,500`: does it fit an 8,192-token window? What if the prompt grows to 7,000?
- List three product problems that are really token-budget problems (e.g. "it forgot the start of the chat").

## Recall check
**Q:** What does an LLM fundamentally do at each step?
**A:** Predicts the next token from all previous tokens, then appends it and repeats.

**Q:** What is the context window, and what counts against it?
**A:** The maximum tokens the model can handle at once; the prompt (input) and the generated answer (output) both count.

**Q:** Why do long conversations cost more per turn?
**A:** The API is stateless. The whole history is resent as input on every turn, so input tokens keep growing.

**Q:** Why can't you rely on a rule like "4 characters per token"?
**A:** It's only an approximation for English prose; real counts depend on the model's tokenizer and the kind of text (code, numbers and other languages differ).
