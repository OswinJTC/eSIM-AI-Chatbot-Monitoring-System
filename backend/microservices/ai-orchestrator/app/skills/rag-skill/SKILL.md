---
name: rag-skill
description: >-
  Use for factual knowledge-base or uploaded-document questions: refund policy,
  refund eligibility/process, activation how-to, plan coverage, troubleshooting,
  manuals, reports, resumes, policies, and other document-grounded answers,
  including Chinese how-to/policy questions like 退款容易嗎 or 怎麼啟用. Do not use
  for authenticated personal account data or account actions.
---

## Instructions

Use this skill whenever the answer could plausibly be in the indexed knowledge base
(Qdrant). The KB may contain eSIM service docs OR any admin-uploaded files
(resumes, reports, manuals). If retrieval returns nothing relevant, the skill will
say so honestly rather than hallucinate.

## Examples

- Can I use eSIM in Japan?
- How do I activate my eSIM on iPhone?
- What is your refund policy?
- Summarise the document I uploaded.
