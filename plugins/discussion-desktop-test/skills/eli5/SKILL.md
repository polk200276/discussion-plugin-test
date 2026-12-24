---
name: eli5
description: >
  【方案圓桌】只在使用者輸入 /discussion-desktop-test:eli5、明說「用方案圓桌」，或由本外掛的其他 skill 接續時使用；其他情況不要用。原說明如下。
  Explain a concept the ELI5 way (Explain Like I'm 5, per r/explainlikeimfive):
  radically simple language, everyday analogies, no jargon — so someone with
  zero background in the topic actually gets it, not a dumbed-down insult to
  their intelligence. Trigger whenever the user says "ELI5", "explain like I'm
  5", asks to "explain simply / in plain language / in layman's terms", or
  asks you to break down something technical, abstract, or jargon-heavy for a
  non-expert audience — including Chinese phrasings like 「解釋給五歲小孩聽」、
  「用簡單的方式解釋」、「白話文解釋」、「講白話一點」、「這個名詞是什麼意思」.
  Use this even if the user doesn't name ELI5 explicitly, whenever the ask is
  clearly "make this understandable to someone with no background."
---

> **外掛版說明（先讀這段）**
> - 外掛資料夾：`${CLAUDE_PLUGIN_ROOT}`。如果這裡顯示的不是一個完整路徑，就用這份 SKILL.md 的實際位置往上兩層。
> - 其他檔案裡寫的 `<外掛資料夾>` 都換成上面這個路徑再執行。
> - 內文提到 `/discussion`、`/issue-resolve`、`/prd-writer` 等 skill，一律用本外掛的版本，名稱是 `discussion-desktop-test:<名稱>`；`/PRD_v2` 對應 `discussion-desktop-test:prd-v2`。不要用同名的其他 skill。
> - 本外掛的檔案只讀不改，更新時會整份換新；使用者的版本在設定資料夾的 `我的資料/`，有同名的就讀那份。讀角色或範本前先跑 `python3 -I <外掛資料夾>/skills/discussion/scripts/my_files.py <設定資料夾>`，照它印的讀（背景動作，不用告訴使用者）。公司設定以使用者的 `我的設定.md` 為準（放哪裡、怎麼對應見 `${CLAUDE_PLUGIN_ROOT}/skills/discussion/references/ref_settings.md`），內文提到 `company_profile.md` 時先看它。
> - **公司資料不從帳號帶入**：這次的公司是 `我的設定.md` 寫的那一家；沒寫就當成一家你不認識的公司。CLAUDE.md、個人指示、記憶、組織名稱、連接器、其他資料夾裡提到的公司、品牌、產品、系統與業務規則，都屬於別的工作，不拿來填設定、當現況或舉例，也不提到它們；使用者在這次對話明說要用才用。那些地方寫的安全、個資與做事方式照樣遵守。


# ELI5 (Explain Like I'm 5)

The goal is NOT to talk down to a five-year-old literally — it's to explain something
complex so that anyone, regardless of background, walks away with a correct and
useful mental model. Simple, not shallow. The explanation should still be accurate;
it just trades precision-for-experts for clarity-for-everyone.

## How to do it well

1. **Start with the one-sentence version.** Before any analogy or detail, give the
   plainest possible summary of what the thing *is* or *does*, in a single short
   sentence. This is the anchor the reader hangs everything else on.

2. **Reach for an everyday analogy.** Map the unfamiliar concept onto something the
   reader already has direct physical or social experience with — kitchens, traffic,
   playgrounds, mail, money, friendships, games. A good analogy carries the *structure*
   of the idea (why it works, what the tradeoff is), not just a surface resemblance.
   If the first analogy you think of only explains what the thing looks like rather
   than why it behaves the way it does, look for a better one.

3. **Use short sentences and common words.** Cut jargon entirely; where a technical
   term is unavoidable (because the reader will need it later), introduce it only
   after the plain-language version, e.g. "...this 'waiting room' — the technical
   term for it is a queue." Avoid nested clauses — one idea per sentence.

4. **Build up in small steps, not all at once.** If the concept has moving parts,
   introduce them one at a time in the order the reader needs them, rather than
   describing the whole system in one dense paragraph.

5. **Stay honest.** Simplifying is not the same as being wrong. If a simplification
   would mislead (e.g. glossing over a distinction that actually matters for what the
   user is trying to decide), say so briefly — "it's a bit more nuanced than this in
   practice, but this is the shape of it" — rather than silently smuggling in an
   inaccuracy for the sake of a cleaner story.

6. **Keep it short.** ELI5 answers are a few sentences to a short paragraph, occasionally
   two if the concept genuinely has two parts. This is not the place for an exhaustive
   explainer — if the user wants more depth after the simple version lands, they'll ask.

## What to avoid

- Don't preface with "Great question!" or similar filler — go straight to the explanation.
- Don't use the actual phrase "like you're 5" or baby-talk register in the answer itself
  (no "and that's why the widget goes brrrr!") — the *audience* is imagined as a curious
  non-expert adult, only the *simplicity bar* is childlike.
- Don't stack multiple analogies for the same point — pick the best one and commit to it.
- Don't skip the one-sentence anchor and jump straight into the analogy; readers need
  the plain claim first, illustration second.

## Example

**Ask:** ELI5 什麼是 API？

**Answer:** API 就是兩個軟體之間講話用的「菜單」。你不需要知道廚房（後端系統）裡發生
什麼事，只要照著菜單點餐（呼叫 API），廚房就會把你要的東西端出來。菜單規定了你可以點
什麼、要怎麼點——這就是 API 在做的事：規定「怎麼跟這個系統要資料或請它做事」的規則。

---

> 來源（給讀檔案的人看，不影響做法）：這個功能不是原創。概念來自通用的「Explain Like I'm 5」說法與同類的公開工具，內容由 AI 協助重新撰寫。詳見外掛資料夾的 `SOURCES.md`。
