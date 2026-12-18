# ResolveLoop AI — Self-Improving E-Commerce Refund & Dispute Agent

Built using **Hindsight (Vectorize)**, **Groq**, and **Streamlit**.

## The Problem
E-commerce stores lose money on two opposite refund errors:
- **Approving bad claims** (repeat "empty box" fraud, unverified non-delivery claims).
- **Denying legitimate customers** (blindly applying a rigid 7-day return rule even when a product batch is defective or a courier scans parcels "Delivered" early), triggering bank chargebacks and angry reviews.

A stateless AI chatbot repeats the same errors every day because it remembers nothing about past outcomes.

## Why Hindsight (Passes the "SQL Test")
A normal database table can look up a single customer's email or preference. **ResolveLoop AI** uses Hindsight to connect clues **across unrelated buyers, product batches, couriers, and its own past errors**—improving its decision quality over time without anyone rewriting rules or prompts.

## How It Uses Hindsight Efficiently
1. **Distilled `retain()`:** Groq compresses each resolved claim and feedback note into one structured Lesson Record before storing it in Hindsight, lowering token noise and cost.
2. **Three-Lens `recall()`:** Queries Hindsight separately for (a) the agent's own past mistakes (`agent_mistake`), (b) shared product batch/courier patterns, and (c) the buyer's claim history, deduplicating before sending context to the LLM.
3. **Event-Triggered `reflect()` Playbook:** Synthesizes a Living Refund Playbook only when outcome feedback is saved (or manually refreshed) and caches it in `playbook_cache.json`, avoiding redundant `reflect()` calls on routine claims.
4. **Closed-Loop Outcome Scoring:** Store managers mark decisions as **Good Call** or **Wrong Call** with a dollar cost and reason; the agent saves the distilled lesson, rebuilds its playbook, and applies the correction immediately on the next similar claim.

## Project Structure
- `soc_engine.py` — Hindsight thread-safe client, 3-lens `recall()`, distilled `retain()`, event-triggered `reflect()`, Groq decision logic, and simulated demo/benchmark data.
- `seed_alerts.py` — Optional CLI script to pre-load 8 simulated historical store lessons and generate the initial playbook.
- `app.py` — Streamlit UI with Live Claim Desk, side-by-side OFF vs. ON comparison, feedback loop, 6-Claim Replay Benchmark, and Living Playbook efficiency tab.

## Quick Start (Windows)
1. Install dependencies in your virtual environment:
   ```powershell
   pip install streamlit groq hindsight-client python-dotenv pandas
   ```
2. Create a `.env` file in the project folder:
   ```env
   HINDSIGHT_API_KEY=your_hindsight_api_key
   GROQ_API_KEY=your_groq_api_key
   ```
3. Load the 8 simulated store lessons (or click **Load 8 Historical Lessons** in the app sidebar):
   ```powershell
   .\venv\Scripts\python.exe seed_alerts.py
   ```
4. Launch the dashboard:
   ```powershell
   .\venv\Scripts\python.exe -m streamlit run app.py
   ```

## 60-Second Live Demo Flow
1. **Tab 2 (6-Claim Replay Benchmark):** Run Cold AI (Memory OFF) vs. ResolveLoop AI (Memory ON) live to compare accuracy and estimated dollar value protected.
2. **Tab 1 — Scenario 1 (`Earbuds Batch #E9`, Day 8):** Unseen product batch -> agent follows the 7-day baseline rule and chooses `DENY_CLAIM`.
3. **Click "Wrong Call":** Mark it wrong with `FREE_REPLACEMENT`, `$45` chargeback cost, and save. The app compresses the lesson, saves it to Hindsight, and rebuilds the Living Playbook.
4. **Tab 1 — Scenario 2 (`Earbuds Batch #E9`, Day 9, different buyer):** Click **Evaluate (Memory ON)** -> the agent recalls its own `$45` mistake from Scenario 1 and flips to `FREE_REPLACEMENT`.

*Note: All orders, customer names, batch numbers, and dollar figures in the demo dataset are simulated for benchmarking.*