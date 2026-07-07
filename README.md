# NEWSLENS
### *the internet is screaming. we translated it.*

```
35,913+ articles ingested.  1,500+ summaries distilled.  infinite cope filtered out.
```

> five publishers cover the same story five different ways.  
> newslens reads all five, finds what's real, and hands you one brief.  
> quick enough for the scroll. deep enough for the second read.

![NewsLens Hero](assets/hero.png)

---

```
┌─────────────────────────────────────────────────────────────────┐
│                                                                 │
│   Indian Express  ──┐                                          │
│   The Hindu       ──┤                                          │
│   Times of India  ──┼──▶  NLP pipeline  ──▶  one brief  ──▶  you
│   NDTV            ──┤                                          │
│   BBC India       ──┘                                          │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## what's actually happening under the hood

the pipeline runs daily. no hand-holding, no manual curation.

```
rss feeds scraped across 5 major indian + global publishers
          ↓
articles deduplicated + clustered by topic
          ↓
NLP summarization → category tagged → priority scored
          ↓
stored to supabase, summary published to kaggle dataset
          ↓
RAG layer built on top for Q&A on the full corpus
          ↓
you open the app. it's already done.
```

---

## what a brief looks like

![NewsLens Brief Card](assets/brief-card.png)

every card shows: what happened · who covered it · highlights · when it was filed · vote score

---

## the numbers (live, as of jun 2026)

| stat | count |
|---|---|
| articles in pipeline | 30,913 |
| ai-generated summaries | 1,379 |
| kaggle dataset entries | 1,269 |
| news sources | 5 |
| categories tracked | 7 |

![NewsLens Dashboard](assets/dashboard.png)

---

## what gets covered

`politics` `sports` `world` `economy` `science & tech` `society` `other`

![NewsLens Analytics](assets/analytics.png)

source breakdown: Indian Express · The Hindu · Times of India · NDTV · BBC India

---

## the stack

| layer | tech |
|---|---|
| pipeline | python, feedparser, scheduled scraper |
| nlp | transformers-based summarization |
| backend | supabase (postgres) |
| frontend | next.js 14, tailwind, recharts |
| rag system | retrieval-augmented QA on the corpus |
| deployment | render (pipeline) + vercel (frontend) |
| public dataset | [kaggle — newslens summaries](https://kaggle.com) |

---

## two products, one corpus

**newslens** — the brief reader. daily summaries, trending topics, vote on what matters.

**newslens rag** — ask anything about the news corpus. streamlit app. answers grounded in actual articles, not hallucinations.

---

## run it locally

```bash
git clone https://github.com/yourusername/newslens
cd newslens
pip install -r requirements.txt       # pipeline
npm install                            # frontend
```

```env
# .env
SUPABASE_URL=your_url
SUPABASE_KEY=your_key
```

```bash
python pipeline/run.py     # scrape + summarize
npm run dev                # frontend → localhost:3000
```

---

## project structure

```
newslens/
├── pipeline/
│   ├── scraper.py          # rss ingestion
│   ├── summarizer.py       # nlp layer
│   ├── categorizer.py      # topic tagging
│   └── run.py              # daily cron entrypoint
├── rag/
│   ├── indexer.py          # builds vector store
│   └── app.py              # streamlit QA interface
├── web/
│   ├── app/                # next.js frontend
│   └── components/
└── data/
    └── summaries.csv       # exportable corpus
```

---

## the kaggle dataset

1,269 AI-generated news summaries. open. downloadable. citable.

structured as: `headline · summary · category · sources · date · article_id`

built for: NLP research, media bias analysis, summarization benchmarking, anyone who wants clean Indian news data.

→ [view on kaggle](#)

---

## what this isn't

not a news aggregator. those already exist.  
not a chatbot wrapper. the NLP pipeline is the product.  
not opinion. summaries are balanced by design — multiple sources, one brief.

---

## roadmap

- [ ] bias detection layer per source
- [ ] email digest (weekly brief drops)  
- [ ] regional language support
- [ ] public API for the summary corpus
- [ ] topic tracking over time (story arcs)

---

## license

MIT. use the dataset, fork the pipeline, build something.

---

*built in pune. fueled by the need to actually understand what's happening.*
