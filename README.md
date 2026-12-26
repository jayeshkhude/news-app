# NEWSLENS
### *the internet is screaming. we translated it.*

```
60k articles ingested.  2,000+ summaries distilled.  infinite cope filtered out.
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

## the numbers

| stat | count |
|---|---|
| articles in pipeline | 60k |
| ai-generated summaries | 2,000+ |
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

## Cloud LLM configuration

NewsLens uses one shared client in `backend/llm_client.py` for pipeline
summaries, ranking, and custom summaries. It uses the OpenAI Python SDK's
chat-completions interface and makes no local-model or local-inference calls.
The current provider is Groq through its OpenAI-compatible API.

Configure these variables in `.env` or the deployment environment. The first
four are required; timeout and retry settings default to 30 seconds and 2
retries.

| Variable | Purpose | Example |
|---|---|---|
| `LLM_PROVIDER` | Provider label; the configured API must use the compatible protocol | `groq` |
| `LLM_BASE_URL` | Provider's HTTPS OpenAI-compatible API base URL | `https://api.groq.com/openai/v1` |
| `LLM_API_KEY` | Provider API key; keep it secret | — |
| `LLM_MODEL` | Model ID supported by that provider | `provider-model-id` |
| `LLM_TIMEOUT` | Per-request timeout in seconds (greater than 0, at most 300) | `30` |
| `LLM_MAX_RETRIES` | SDK retries for transient errors (integer from 0 to 5) | `2` |

To change models or compatible providers, update these values in Render's
environment configuration and redeploy; no source change is needed. The
provider must support OpenAI-compatible chat completions and the parameters
NewsLens uses (`messages`, `max_tokens`, and `temperature`). Providers requiring
a different API need a dedicated adapter in `backend/llm_client.py`.

Configuration and API errors are sanitized. Check the required values, HTTPS
base URL, credentials, and model if requests fail; timeouts and retries are
bounded by the configured settings.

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
