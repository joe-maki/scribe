# Citation and attribution accuracy in LLM-generated text: cited-but-unsupported claims

Research notes compiled 2026-12-14. Scope: how often LLM claims carry a citation that does not (or only partly) support them; how attribution is evaluated; the human baseline; automated checkers on partial or nuanced cases; whether citations create false reassurance. Items marked [PREPRINT] are arXiv v1 papers not yet peer-reviewed. Items marked [SECONDARY] were taken from a search snippet or secondary summary and not checked against the primary text.

---

## 1. Key studies on attribution and verifiability: how often are cited claims fully supported, partly supported or unsupported?

### Takeaway
Across 2023–2026 audits, roughly 50–75 % of LLM-generated cited statements are fully supported by their citations. The rest are partly supported or unsupported. Response-level rates are worse: in medicine, 50–90 % of answers contain at least one statement its sources do not support. Newer work (2024–2026) finds that "every citation supports its sentence" still lets through overstatement ("smoothing", overgeneralization) and post-rationalized citations.

### Cited Findings

**Liu, Zhang & Liang 2023, "Evaluating Verifiability in Generative Search Engines" (arXiv Apr 2023; Findings of EMNLP 2023)**
- Human audit of Bing Chat, NeevaAI, perplexity.ai and YouChat on 1,450 queries, scraped Feb–Mar 2023. On average only **51.5 % of generated sentences are fully supported by their citations (citation recall)**, and only **74.5 % of citations support their associated sentence (citation precision)**. — [Liu et al. 2023](https://arxiv.org/abs/2304.09848)
- Annotators gave a three-way label per citation. **Full support**: "all of the information in the statement is supported by the citation." **Partial support**: "some of the information in the statement is supported by the citation, but other parts are not supported (e.g., missing or contradictory)." **No support.** The statement-level recall judgement is binary and follows AIS. A partially supporting citation counts toward precision only when the union of the statement's citations fully supports it, as in a two-part claim where each citation backs one part. — [Liu et al. 2023 (PDF §2.4)](https://arxiv.org/pdf/2304.09848)
- Supported statements usually copy or closely paraphrase the source: mean BLEU 31.3 and BERTScore F1 73.2 between statement and evidence. Systems with higher similarity have higher citation precision (r = 0.80). The authors describe this as a faithfulness-vs-abstractiveness trade-off: "extractively copied text is almost always fully supported", while "systems that frequently deviate from cited content (resulting in low citation precision) may have greater freedom to generate fluent responses." — [Liu et al. 2023 (PDF §4.3–4.4)](https://arxiv.org/pdf/2304.09848)
- Citation precision is **inversely correlated with perceived utility (r = −0.96)** across the four engines. "The responses that seem more helpful are often those with inaccurate citations… This facade of trustworthiness increases the potential… to mislead users." Caveat: this r is computed over only 4 systems. — [Liu et al. 2023](https://arxiv.org/pdf/2304.09848)

**ALCE, Gao et al. 2023 ("Enabling LLMs to Generate Text with Citations", EMNLP 2023)**
- Abstract: on ELI5, "even the best models lack complete citation support 50% of the time." — [Gao et al. 2023](https://arxiv.org/abs/2305.14627)
- Citation recall / precision (%), ChatGPT vanilla with 5 passages: ASQA 73.6/72.5; QAMPARI 20.5/20.9; ELI5 51.1/50.0. GPT-4 with 20 passages: ASQA 73.0/76.5, ELI5 48.5/53.4. Best ELI5 was ChatGPT with reranking at 69.3/67.8. — [Gao et al. 2023 (HTML)](https://arxiv.org/html/2305.14627)
- Scoring uses the TRUE NLI model (T5-11B) under the AIS framework, which is binary entailment. The authors note that **"the NLI model cannot detect partial support"**: a partially supporting citation can be labelled irrelevant, so automatic precision runs lower than human precision, because human annotators count partial support as precise. — [Gao et al. 2023 (HTML)](https://arxiv.org/html/2305.14627)

**AIS, Rashkin et al. (2021 preprint; Computational Linguistics 2023)**
- This is the framework most later work builds on. It asks whether a statement is "attributable to identified sources", meaning a generic reader would agree "according to P, s". The judgement is binary, and partial support is not attributable. Later papers cite it this way: [Liu et al. 2023](https://arxiv.org/pdf/2304.09848), [Gao et al. 2023](https://arxiv.org/html/2305.14627). I did not fetch the AIS paper itself.

**ExpertQA, Malaviya et al. (arXiv Sep 2023; NAACL 2024)**
- 484 experts in 32 fields wrote questions and then judged system answers to their own questions. Attribution labels were {Complete, Partial or Incomplete, Missing, N/A}. — [ExpertQA (ACL Anthology)](https://aclanthology.org/2024.naacl-long.167/)
- High-stakes fields have many incomplete attributions: **medicine 35 %, law 31 %**. 51 % of medical attributions come from sources experts rated unreliable. Retrieve-and-read systems leave 18 % of cite-worthy claims without attribution. Post-hoc attribution systems attach a citation to every claim by design but "return more incomplete attributions." Only just over half of claims were rated "definitely correct". — [ExpertQA (arXiv HTML)](https://arxiv.org/html/2309.07852v2)
- AutoAIS (share of cite-worthy claims with complete support): gpt4 without retrieval .156; bing_chat .320; retrieve-and-read with GPT-4 .689–.778; post-hoc retrieval with GPT-4 .241–.281. — [ExpertQA Table 5](https://arxiv.org/html/2309.07852v2)
- The per-system Complete/Partial/Missing split appears only in a figure (Fig. 5). I could not extract exact numbers; the raw labels are in the [GitHub repo](https://github.com/chaitanyamalaviya/expertqa).

**SourceCheckup, Wu et al. (Stanford; arXiv Feb 2024 as "How well do LLMs cite relevant medical references?"; Nature Communications 16:3615, 16 Apr 2025)**
- arXiv v1 (Feb 2024): 1,200 generated medical questions and more than 40K statement–source pairs. "Between ~50% to 90% of LLM responses are not fully supported by the sources they provide." Even GPT-4 with retrieval (RAG) had about 30 % of individual statements unsupported, and nearly half of its responses were not fully supported. — [Wu et al. arXiv 2402.02008](https://arxiv.org/abs/2402.02008)
- Nature Communications version (2025): a human expert found **only 40.4 % (95 % CI 30.7–50.1) of GPT-4o-with-RAG responses fully supported** by their citations; the automated pipeline gave 42.4 %. The paper says LLMs "frequently cite medical references that do not fully support, or even contradict, their responses." — [Wu et al. 2025, Nature Communications](https://www.nature.com/articles/s41467-025-58551-6) [SECONDARY: from a search snippet, because the Nature page was auth-walled for fetching]
- Support is binary: supported means "the source contains evidence to support the statement", otherwise not supported. Partial support therefore counts as unsupported. Response-level support means all of a response's statements are supported. — [Wu et al. 2025](https://www.nature.com/articles/s41467-025-58551-6) [SECONDARY]
- Secondary write-ups give "7 LLMs, 800 questions, 58,000 statement–source pairs" for the final version. That conflicts with v1 (5 LLMs, 1,200 questions, 40K pairs), so the scale differs between versions and needs checking against the paper. — [everything-pr summary](https://everything-pr.com/the-citation-accuracy-crisis-inside-stanfords-58000-pair-audit-of-how-often-ai-cites-the) [SECONDARY, low quality]

**Post-rationalized citations: "Correctness is not Faithfulness in RAG Attributions", Wallat, Heuss, de Rijke & Anand (arXiv Dec 2024; ACM ICTIR 2025)**
- The paper separates **citation correctness** (the cited document supports the statement) from **citation faithfulness** (the model actually relied on the document rather than writing from parametric memory and then attaching a document that happens to agree). With Command-R+, inserting short texts into irrelevant documents led to post-rationalized citations in **up to 57 % of adversarial test cases**. This is an adversarial setting, not a natural-use rate. — [Wallat et al. 2024](https://arxiv.org/html/2412.18004v1); [ACM version](https://dl.acm.org/doi/10.1145/3731120.3744592)
- [PREPRINT] Follow-up (Khan & Bhuyan, arXiv 2609.23053, 2026): on Wikipedia-based QA, "roughly one citation in seven is unfaithful". RLVR-trained agents post-rationalize at their base model's rate. — [Khan & Bhuyan 2026](https://arxiv.org/pdf/2609.23053) [SECONDARY: from a search snippet]

**Overstatement despite valid citations: "Quantifying Claim Smoothing by LLM Research Agents", Singha Roy, Wadhwa & Durrett (arXiv Oct 2026) [PREPRINT]**
- Smoothing means reports "assert conclusions more decisive than the citations can support" and collapse conflicting sources into one narrative. They tested 7 deep-research systems on 4 datasets (ResearcherBench, ScholarQA-CS2, DeepResearch Bench II, ResearchRubrics), with the SmoothScore metric on a 1–5 scale. — [Singha Roy et al. 2026](https://arxiv.org/abs/2610.35793)
- **Every system had at least 25 % of claims scoring ≥3, and most systems had more than half of their claims at least materially smoothed.** Gemini Deep Research had 22–35 % of claims severe (≥4), with mean 3.05–3.27. The GPT 5.6 "Luna/Sol" systems had 1–4 % severe, with means 1.66–1.95. Claude Sonnet 5 had means of 2.30–2.55 and Opus 5.5 2.20–2.42. QUEST and DR Tulu were higher. — [Singha Roy et al. 2026 (HTML)](https://arxiv.org/html/2610.35793)
- Three mechanisms. **Unsupported composition**: fragments that are each supported are combined into a stronger conclusion. **Scope expansion**: a result from one specific setup is generalized. **Premature closure**: conclusive language such as "definitively proves". Reports also drop qualifiers and counterevidence. Comparative and overview questions smooth more. — [Singha Roy et al. 2026 (HTML)](https://arxiv.org/html/2610.35793)
- Key quote: "a claim can be labeled *supported* by every one of its cited documents and still smooth over information it omits." — [Singha Roy et al. 2026](https://arxiv.org/html/2610.35793)
- The validity of the measure is moderate. On 73 claims, two humans agreed exactly on 58 % of scores, and 96 % were within one point (α = 0.71). Of the claims the judge scored ≥3, a human also scored ≥3 for only 62 %. — [Singha Roy et al. 2026](https://arxiv.org/html/2610.35793)

**Overgeneralization in LLM science summaries: Peters & Chin-Yee 2025, "Generalization bias in large language model summarization of scientific research", Royal Society Open Science 12(4):241776 (published 30 Apr 2025)**
- 10 LLMs (incl. ChatGPT-4o, ChatGPT-4.5, DeepSeek, LLaMA 3.3 70B, Claude 3.7 Sonnet) produced 4,900 summaries. Most models overgeneralized scientific conclusions even when prompted for accuracy. DeepSeek, ChatGPT-4o and LLaMA 3.3 70B overgeneralized in **26–73 %** of cases. Compared with human-written summaries, LLM summaries were **~5× more likely to contain broad generalizations (OR 4.85, 95 % CI 3.06–7.70)**. Newer models did worse than older ones, and prompting for accuracy could make it worse. — [Peters & Chin-Yee 2025](https://royalsocietypublishing.org/doi/pdf/10.1098/rsos.241776) [numbers from search-result summaries of the paper; not re-read in full]
- This is a summary task with the source given, not a citation task. It still measures the same failure as the scribe audit: generic or present-tense claims replacing hedged, quantified or past-tense findings.

### Inferences
- Pooling the "fully supported" share across studies gives about 50–75 % of statements in 2023 web-search systems and about 70 % in 2024 GPT-4-RAG medicine. At the response level, only about 10–50 % of answers have every statement fully supported. These rates come from different definitions and datasets, so they show a rough range, not a trend.
- The literature has moved from asking whether the citation exists and is relevant (2023), to whether the passage entails the claim (AIS, ALCE, SourceCheckup), and now to whether the claim is stronger, broader or more closed than the evidence even when entailment checks pass (claim smoothing, generalization bias, post-rationalization). The scribe audit findings (broader scope, firmer certainty, dropped caveats) match the third stage exactly. That stage is the one that passes citation-existence and number-match checks.
- Liu et al.'s copy/paraphrase finding suggests that how close a claim stays to the source wording drives support rates. Abstractive restatement is where unsupported content enters.

### Gaps
- I found no study that reports, on natural (non-synthetic) LLM output, the share of claims that are **partially** supported versus fully supported versus unsupported in a way directly comparable across systems. ExpertQA has this only in a figure. Liu et al. collected per-citation partial labels but the fetched text gives no aggregate partial rate.
- I did not verify per-model figures or the final scale (questions, pairs) in the published SourceCheckup paper.
- Claim smoothing and the "How Are Citations Wrong" taxonomy (§4) are very recent v1 preprints (Oct–Nov 2026), not yet peer-reviewed or replicated.

---

## 2. Full support vs partial support: how often does the claim say more than the source, and how do evaluators handle it?

### Takeaway
Most benchmarks collapse partial support into "not supported" (AIS, AttributionBench, SourceCheckup, ALCE's NLI scorer). Human protocols sometimes credit it (Liu et al.'s precision, ALCE's human annotators). Where partial or extrapolatory support is measured, it is common, at roughly a third of attributions in expert medical and legal answers, and it is the hardest category for both humans and machines to label consistently.

### Cited Findings
- **Binary collapse is the norm.** AttributionBench (Li et al., Findings of ACL 2024) unifies seven datasets (ExpertQA, Stanford-GenSearch, AttributedQA, LFQA, BEGIN, AttrEval-GenSearch, HAGRID) into "Attributable" vs "Not Attributable". Only "Attributable", "Fully attributable" or "Completely supported" count as attributable; "Partially support" and the like become Not Attributable. It notes that earlier label spaces were binary (Bohnet et al. 2022), three-way support/partial/none (Liu et al. 2023), or attributable/contradictory/extrapolatory (Yue et al. 2023). — [AttributionBench (ACL Findings 2024)](https://aclanthology.org/2024.findings-acl.886.pdf); [project page](https://osu-nlp-group.github.io/AttributionBench/)
- **AttrScore (Yue et al., Findings of EMNLP 2023)** defines **Extrapolatory**: "The reference lacks sufficient information to validate the generated answer". This is the category closest to a claim saying more than the source. The others are Attributable ("fully supports") and Contradictory. — [Yue et al. 2023 (PDF)](https://arxiv.org/pdf/2305.06311)
- **Human vs automatic handling diverges.** In ALCE, human annotators counted "partially supports" as precise while the NLI scorer could not detect partial support, which pushed automatic precision below human precision. Agreement between human and automatic labels was κ = 0.698 for recall and κ = 0.525 for precision. — [Gao et al. 2023](https://arxiv.org/html/2305.14627)
- **Prevalence where it is measured:** ExpertQA found incomplete attribution in 35 % of medicine and 31 % of law attributions. — [ExpertQA](https://arxiv.org/html/2309.07852v2)
- **Annotator information mismatch makes partial labels unstable.** In AttributionBench's error analysis, about 26.8 % of model "errors" came from annotators having seen more context (the whole webpage) than the extracted evidence the model saw. Some gold labels may count a claim as supported by text outside the quoted snippet. — [AttributionBench](https://aclanthology.org/2024.findings-acl.886.pdf)
- **Overstatement types in the newest taxonomy** (Liu, Zhou, Portet & Labbé, arXiv Nov 2026, "How Are Citations Wrong?") [PREPRINT]. Nine error categories plus Correct, including **Over-Generalization** ("a specific finding is expanded into a broader, unjustified claim"), **Over-Specific**, **Partial Evidence** ("the source supports only part of the claim"), Numeric Error, Opposite, Entity Error, No Evidence, Tortured Phrase and Other. There is no separate category for certainty inflation or dropped caveats. — [Liu et al. 2026](https://arxiv.org/html/2611.38957)
- **Claim smoothing** (2026 preprint) names three types: unsupported composition, scope expansion and premature closure. It adds dropped qualifiers and counterevidence as a recurring feature. — [Singha Roy et al. 2026](https://arxiv.org/html/2610.35793)

### Inferences
- A binary entailment check ("does the passage support the claim?") is designed to fail partial support closed. In practice, though, both NLI models and LLM judges often pass partly supported claims (§4). So the binary label does not give the strictness it appears to.
- For a notes tool, the useful distinctions seem to be scope (population, setting, time), certainty or modality (hedge vs assertion), and caveat retention. These match the 2026 taxonomies (over-generalization, premature closure, dropped qualifiers). No benchmark I found scores these three separately on natural LLM output.

### Gaps
- No study found that reports the frequency of **dropped caveats** specifically, separate from overgeneralization.
- I found no inter-annotator agreement figure specific to the partial-support label. Liu et al. and ExpertQA do not report one in the text I could access.

---

## 3. Human-written citation accuracy baseline (quotation errors in the scientific literature)

### Takeaway
Human scientific authors misrepresent what their cited source says in roughly 17–25 % of citations, with "major" errors (source does not support or contradicts) in about 8–12 %. These rates have not improved in four decades. LLM unsupported-statement rates (about 25–50 % of statements) are roughly 2–4× the human major-error rate, but the definitions and samples differ, so the comparison is indicative only.

### Cited Findings
- **Jergas & Baethge 2015**, "Quotation accuracy in medical journal articles—a systematic review and meta-analysis", PeerJ 3:e1364. 28 studies. **Total quotation error 25.4 %, major errors 11.9 %.** — [secondary summary via search](https://peerreviewcongress.org/abstract/quotation-inaccuracy-in-medicine-a-systematic-review-and-meta-analysis); the figures are also quoted in [Liu et al. 2026](https://arxiv.org/html/2611.38957) [figures not checked against the PeerJ abstract]
- **Baethge & Jergas 2025 update**, "Systematic review and meta-analysis of quotation inaccuracy in medicine", Research Integrity and Peer Review 10:13 (published 23 Jul 2025). 46 studies, about 32,000 quotations, searched to Oct 2023. **Total errors 16.9 % (95 % CI 14.1–20.0; 95 % prediction interval 5–46 %); major 8.0 % (6.4–10.0); minor 7.8 % (5.7–10.5).** Heterogeneity is very high (I² = 98 % total, 94 % major). — [Baethge & Jergas 2025 (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC12285159/)
  - Definitions: **major** means "a quotation seriously misrepresents the source", i.e. the claim does not accord with the source. **Minor** means inconsistencies not severe enough to contradict the claim (e.g., a small error in an incidence rate). The paper does not use "overstatement" or "partial support" as categories. — [same](https://pmc.ncbi.nlm.nih.gov/articles/PMC12285159/)
  - Re-running the 2015 data with the 2025 method (imputed data) gives 17.0 % (12.9–22.0). The fall from 25.4 % to 16.9 % is therefore mostly methodological, not a real improvement. — [same](https://pmc.ncbi.nlm.nih.gov/articles/PMC12285159/)
  - **No improvement over time**: meta-regression slope −0.002 (95 % CI −0.03 to 0.02, p = 0.85). Rates have been constant since the 1980s. — [same](https://pmc.ncbi.nlm.nih.gov/articles/PMC12285159/)
- **Smith & Cumberledge 2020**, "Quotation errors in general science journals", Proc. R. Soc. A 476:20200538. 250 citations in high-impact general-science journals; **about 25 % quotation-error rate**. — [paper](https://royalsocietypublishing.org/doi/full/10.1098/rspa.2020.0538); breakdown via [Krebs blog summary](https://www.zoology.ubc.ca/~krebs/ecological_rants/on-citations-and-scientific-research-in-ecology/) [SECONDARY]
- **History journals** (Cumberledge, Smith & Riley, Scientometrics 2023): 24.27 % error rate. — [Scientometrics 2023](https://dl.acm.org/doi/abs/10.1007/s11192-023-04755-w) [SECONDARY: search snippet]
- Individual studies range from 6.7 % to over 80 %, with large heterogeneity. — cited in [Liu et al. 2026](https://arxiv.org/html/2611.38957)
- Terminology: **citation errors** are bibliographic mistakes (author, year, pages). **Quotation errors** are misrepresentations of content. Popular sources often conflate them, e.g. "one in four references contains errors". — [Krebs summary](https://www.zoology.ubc.ca/~krebs/ecological_rants/on-citations-and-scientific-research-in-ecology/); [search note on Lancet audit wording](https://www.thelancet.com/journals/lancet/article/PIIS0140-6736(26)00603-3/fulltext) [SECONDARY]
- Direct human-vs-LLM comparison on the same task: Peters & Chin-Yee found LLM science summaries **~4.85× more likely** than human-written summaries to contain broad generalizations. — [Peters & Chin-Yee 2025](https://royalsocietypublishing.org/doi/pdf/10.1098/rsos.241776)

### Inferences
- The human major-error rate (about 8–12 %) is the closest analogue to "unsupported" in LLM studies. The human total rate (about 17–25 %) includes minor distortions, which partly overlap with "partially supported". On that reading, LLMs in 2023–2024 audits (25–50 % of statements not fully supported) are clearly worse than published human scientists. The one same-task comparison (generalization bias, OR ≈ 4.85) points the same way.
- Expert humans still get about 1 in 6 wrong. A scribe-style audit should not expect a 0 % rate even from careful human notes, and human checkers of claims are not infallible either (see κ values in §2 and §4).

### Gaps
- I found no study that applies the same quotation-accuracy protocol (major/minor) to both LLM-written and human-written cited claims on the same sources. Peters & Chin-Yee comes closest but covers summaries, not citations.
- I did not find human-baseline rates specifically for overgeneralization or certainty inflation in human citations, as distinct from "major/minor".

---

## 4. Automated attribution checkers (NLI-based, LLM-based): accuracy on partial-support and nuanced cases

### Takeaway
Automated checkers do well on clear cases (no evidence, wrong number) but poorly on nuance. Binary attribution reaches only about 60–80 % macro-F1 for GPT-4-class judges on realistic data. On the categories that matter most for overstatement, frontier 2026 LLM judges score F1 ≈ 0.43 on partial evidence and ≈ 0.53 on over-generalization, versus ≈ 0.87 on numeric errors and ≈ 0.99 on no evidence. Most checker errors come from missing fine-grained details.

### Cited Findings
- **AttrScore (Yue et al. 2023)**: zero-shot GPT-4 per-class F1 on the realistic AttrEval-GenSearch set (from New Bing, 12 domains) was 87.3 attributable, 45.0 contradictory, 89.6 extrapolatory, 85.1 overall. On the simulated set it was much lower: 58.7 / 23.2 / 61.5, overall 55.6. ChatGPT zero-shot scored 55.0 overall on GenSearch. Fine-tuning small models raised overall from about 34–41 to 66.0–71.3. "All models struggle with contradictory errors", most often treating them as attributable. — [Yue et al. 2023](https://arxiv.org/pdf/2305.06311)
  - GPT-4 error analysis: **30.6 % fine-grained information insensitivity** (numbers, dates, times); 22.2 % misreading the task or logical relations; **13.9 % symbolic operators, e.g. failing to tell "=" from "≈"**. In the remaining cases it relied on its own knowledge instead of the reference. — [Yue et al. 2023](https://arxiv.org/pdf/2305.06311)
- **AttributionBench (Li et al., Findings of ACL 2024)**: "even a fine-tuned GPT-3.5 only achieves around 80% macro-F1" on the binary task, in- and out-of-distribution. Zero-shot GPT-3.5 and GPT-4 exceed 80 % on short-evidence sets (AttributedQA, AttrEval-GenSearch) but reach only about 60–70 % on long-evidence sets (Stanford-GenSearch, HAGRID) and **under ~60 % on ExpertQA**. — [AttributionBench](https://aclanthology.org/2024.findings-acl.886.pdf)
  - Error analysis of 300+ GPT-3.5 CoT errors: **over 66 % from insensitivity to fine-grained information**, meaning overlooking details or failing at the summarization and inference humans do. About 26.8 % came from human annotators seeing more context than the model. An example of fine-grained insensitivity: the claim "became a traitor" against evidence "fell out of favor with the regime". — [AttributionBench](https://aclanthology.org/2024.findings-acl.886.pdf); [project page](https://osu-nlp-group.github.io/AttributionBench/)
- **NLI checkers (TRUE T5-11B) on expert data (ExpertQA)**: zero-shot precision .88, **recall .38**, F1 .53 against expert attribution labels. Fine-tuned on ExpertQA it reached P .82 / R .91 / F1 .86. In ALCE, NLI-vs-human accuracy was 85.1 % for recall and 77.6 % for precision, and the NLI model "cannot detect partial support". — [ExpertQA](https://arxiv.org/html/2309.07852v2); [ALCE](https://arxiv.org/html/2305.14627)
- **SourceCheckup verifier (GPT-4-based)** agreed with a consensus of 3 doctors on 88.7 % of pairs (88 % in v1), higher than the doctors agreed with each other. That suggests the human ceiling is also low. — [Wu et al. 2025](https://www.nature.com/articles/s41467-025-58551-6) [SECONDARY]; [arXiv v1](https://arxiv.org/abs/2402.02008)
- **Per-category detection, frontier 2026 models** (Liu, Zhou, Portet & Labbé, arXiv Nov 2026) [PREPRINT]. 1,453 citations, with errors injected synthetically into SciCiteVal and Qasper contexts. Category counts therefore reflect the design, not real-world prevalence. 8 LLMs tested. Best per-category F1:
  - No Evidence 0.99
  - Numeric Error 0.87
  - Tortured Phrase 0.82
  - Opposite 0.73
  - Entity Error 0.55
  - **Over-Generalization 0.53 (range 0.28–0.53)**
  - **Over-Specific 0.52**
  - **Partial Evidence 0.43 (range 0.19–0.43)**, the hardest category
  - Binary correct/incorrect reaches 96.93 macro-F1, but the 10-way macro-F1 is only 60.08.
  - Thinking mode adds +13.0 macro-F1 on the 10-way task but only +1.4 on binary. Its gains are largest on over-generalization and over-specific (+0.24 to +0.37 for some models).
  - Inter-annotator κ was 0.63–0.76.
  - Source: [Liu et al. 2026](https://arxiv.org/html/2611.38957)
- **SmoothScore judge vs human** (2026) [PREPRINT]: 56 % exact agreement, 93 % within one point, α = 0.68. Of claims the judge scored as smoothed (≥3), a human also scored ≥3 for only 62 %. — [Singha Roy et al. 2026](https://arxiv.org/html/2610.35793)
- **FActScore-style factuality on ExpertQA**: micro-F1 0.844 overall, but only **0.119 F1 on non-factual claims**. Automatic estimators struggle to flag the bad claims specifically. — [ExpertQA](https://arxiv.org/html/2309.07852v2)

### Inferences
- The pattern across 2023–2026 is consistent. Checkers are reliable on surface or extractive errors (missing evidence, changed numbers, reversed polarity) and unreliable on semantic-scope errors (overgeneralization, partial evidence, contradiction hidden in nuance). Those are the categories a hash-check plus number-match pipeline already covers or misses: the deterministic checks catch what LLM checkers also catch easily, and leave the hard residue.
- A binary "supported?" LLM judge looks good (≈97 macro-F1 in the 2026 benchmark) while being weak on the categories that matter (≈0.4–0.5 F1). Asking a checker to name the error type (scope, certainty, caveat, partial) is likely more informative than a yes/no label, and the 2026 paper suggests thinking mode helps most there. This is an inference, untested for this tool.
- With human–human agreement of κ ≈ 0.5–0.76 and doctors agreeing with each other less than with the GPT-4 verifier, "partial vs full support" has a real ambiguity floor. Any audit rate for overstatement carries a wide labelling error band.

### Gaps
- I found no checker benchmark that isolates **certainty inflation** (hedge removal) or **dropped caveats** as their own categories with F1 numbers.
- The 2026 taxonomy benchmark uses synthetic distortions. Detection rates on natural LLM overstatements may differ.
- No public per-category results were found for widely used open checkers such as MiniCheck or AlignScore on partial support; I did not search for these specifically.

---

## 5. Citations as false reassurance: do citations raise trust even when unsupported?

### Takeaway
Yes. Evidence from one controlled experiment and one cross-system correlation shows that citations raise reader trust even when they are random. Trust falls only when readers actually check, and most do not. Systems whose citations are least accurate are rated most useful.

### Cited Findings
- **Ding, Facciani, Poudel, Joyce, Aguinaga, Veeramani, Bhattacharya & Weninger, "Citations and Trust in LLM Generated Responses"** (arXiv Jan 2025; AAAI 2025 per secondary listing). Live experiment in which chatbot answers carried 0, 1 or 5 citations, either valid (from Google Search) or random (URLs from unrelated queries). — [Ding et al. 2025](https://arxiv.org/abs/2501.01303)
  - Citations raised trust relative to none (β = 0.394, p < 0.01), **including random citations**. Random citations were trusted less than valid ones (β = −0.268, p < 0.01) but still more than no citations. — [Ding et al. 2025 (PDF)](https://arxiv.org/pdf/2501.01303)
  - About **42 % of participants checked** the citations. Checking lowered trust, and checked random citations (mean 7.55) fell below the no-citation level (7.73). — [Ding et al. 2025](https://arxiv.org/pdf/2501.01303)
  - One citation and five citations produced similar trust. The authors read citations as "social proof". — [Ding et al. 2025](https://arxiv.org/pdf/2501.01303); also summarized in the survey [arXiv 2508.15396](https://arxiv.org/pdf/2508.15396)
  - Caveat: a single study with commercial-chatbot answers and a self-reported trust scale. A secondary summary (aimodels.fyi) claims citation count mattered, which conflicts with the primary paper. — [aimodels.fyi](https://www.aimodels.fyi/papers/arxiv/citations-trust-llm-generated-responses)
- **Liu et al. 2023**: across 4 engines, perceived utility correlates r = −0.96 with citation precision. The most helpful-seeming answers had the least accurate citations, a "facade of trustworthiness". n = 4 systems, so treat the r as indicative. — [Liu et al. 2023](https://arxiv.org/pdf/2304.09848)
- **Claim smoothing (2026)** [PREPRINT]: smoothed reports "read as confident syntheses but… fail to accurately reflect the underlying documents". Fluent confidence and dense citation can coexist with overstatement. — [Singha Roy et al. 2026](https://arxiv.org/abs/2610.35793)
- **Peters & Chin-Yee 2025**: prompting for accuracy sometimes **increased** overgeneralization, so instructions intended as a safeguard can backfire. — [Peters & Chin-Yee 2025](https://royalsocietypublishing.org/doi/pdf/10.1098/rsos.241776)

### Inferences
- In a notes tool, a hash-verified citation and a matching number are strong signals that a reader (or later agent) will treat as "verified". The trust literature suggests this raises reliance whether or not the claim is supported. A visible "verified" marker could increase over-reliance on exactly the overstatement class that the checks do not cover. This is an untested idea for this tool.
- Since trust drops only when readers actually open the source (about 42 % did in Ding et al.), exposing the cited lines inline next to the claim, rather than only a link or hash, is the closest evidence-based mitigation. This too is an inference, not a tested result.

### Gaps
- I found no study measuring whether **partially supported** (as opposed to random or irrelevant) citations raise trust. Ding et al. used random citations, an easier case to detect on checking. Plausibly, partly supporting citations survive a reader's check more often, but this is unmeasured.
- I found no study of trust effects in personal or research-notes settings, or among expert readers rather than general participants.
