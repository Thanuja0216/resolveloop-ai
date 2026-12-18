import pandas as pd
import streamlit as st
from soc_engine import (
    BENCHMARK_CLAIMS,
    DEMO_PRESETS,
    VALID_DECISIONS,
    evaluate_claim,
    get_cached_playbook,
    get_efficiency_stats,
    record_outcome_feedback,
    refresh_playbook,
    reset_local_cache,
    resolve_keys,
    retain_prebuilt_lesson,
    SEED_LESSONS,
)

st.set_page_config(
    page_title="ResolveLoop AI — Self-Improving Returns Agent",
    page_icon="🔁",
    layout="wide",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.4rem; padding-bottom: 2rem; }
    .badge-on {
        background-color: #dcfce7; color: #166534; padding: 4px 10px;
        border-radius: 12px; font-weight: 600; font-size: 0.82rem; display: inline-block;
    }
    .badge-off {
        background-color: #fee2e2; color: #991b1b; padding: 4px 10px;
        border-radius: 12px; font-weight: 600; font-size: 0.82rem; display: inline-block;
    }
    .decision-pill {
        background-color: #eff6ff; color: #1d4ed8; padding: 5px 12px;
        border-radius: 8px; font-weight: 700; font-size: 1rem; display: inline-block;
        border: 1px solid #bfdbfe;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

env_hindsight_key, env_groq_key = resolve_keys()

# --- SIDEBAR ---
with st.sidebar:
    st.title("ResolveLoop AI")
    st.caption("Self-Improving Refund & Dispute Agent · Hindsight + Groq")
    st.divider()

    st.subheader("API Connection")
    hindsight_input = st.text_input("Hindsight API Key", value=env_hindsight_key, type="password")
    groq_input = st.text_input("Groq API Key", value=env_groq_key, type="password")

    k1, k2 = st.columns(2)
    k1.metric("Hindsight", "Ready" if hindsight_input else "Missing")
    k2.metric("Groq LLM", "Ready" if groq_input else "Missing")

    st.divider()
    st.subheader("Demo Setup")
    st.caption("Load 8 simulated store lessons (Earbuds #E9 stays unseen for your live demo).")
    if st.button("Load 8 Historical Lessons", use_container_width=True):
        try:
            with st.spinner("Saving 8 lessons & building Living Playbook..."):
                for ctx, text in SEED_LESSONS:
                    retain_prebuilt_lesson(lesson_text=text, context_tag=ctx, hindsight_key=hindsight_input)
                refresh_playbook(hindsight_key=hindsight_input)
            st.success("Loaded 8 lessons + refreshed Playbook!")
        except Exception as e:
            st.error(str(e))

    if st.button("Refresh Living Playbook", use_container_width=True):
        try:
            with st.spinner("Running reflect()..."):
                refresh_playbook(hindsight_key=hindsight_input)
            st.success("Playbook refreshed from Hindsight.")
        except Exception as e:
            st.error(str(e))

    st.divider()
    stats_sb = get_efficiency_stats()
    st.caption("Live Memory Efficiency")
    e1, e2 = st.columns(2)
    e1.metric("Lessons", stats_sb["lessons_saved"])
    e2.metric("Size Saved", f"{stats_sb['compression_pct']}%")
    e3, e4 = st.columns(2)
    e3.metric("reflect() Calls", stats_sb["reflect_calls"])
    e4.metric("Cache Hits", stats_sb["reflect_cache_hits"])
    st.metric("Tier 1 Open Chats", stats_sb["open_chats_saved"])


def render_decision_card(out: dict, memory_enabled: bool):
    badge = (
        '<span class="badge-on">Memory ON (ResolveLoop AI)</span>'
        if memory_enabled
        else '<span class="badge-off">Memory OFF (Cold AI)</span>'
    )
    source_note = ""
    if memory_enabled:
        source_note = f" · Playbook: `{out.get('playbook_source', 'cached')}`"

    st.markdown(f"{badge}{source_note}", unsafe_allow_html=True)
    if out.get("open_chat_saved"):
        st.caption("Saved to Tier 1 (`open_chat`) for follow-ups — Living Playbook untouched.")
    st.write("")

    with st.container(border=True):
        top_l, top_r = st.columns([2, 1])
        top_l.markdown(f'<span class="decision-pill">{out["decision"]}</span>', unsafe_allow_html=True)
        top_r.metric("Confidence", f"{out['confidence']}%")

        st.caption("REASONING")
        st.write(out["reasoning"])

        st.caption("PAST LESSON CITED")
        st.info(out["cited_lesson"])

        st.caption("DRAFTED REPLY TO CUSTOMER")
        with st.chat_message("assistant"):
            st.write(out["customer_reply"])

    if memory_enabled:
        with st.expander("2-Tier Hindsight Memory Trace", expanded=True):
            lenses = out.get("recalls_by_lens", {})
            st.markdown("**Tier 2 · Lens 1 — Own Past Mistakes (`agent_mistake`):**")
            for item in lenses.get("mistakes") or ["No matching mistakes recalled."]:
                st.write(f"- {item}")
            st.markdown("**Tier 2 · Lens 2 — Product Batch & Courier Patterns:**")
            for item in lenses.get("product_courier") or ["No matching product/courier lessons recalled."]:
                st.write(f"- {item}")
            st.markdown("**Tier 2 · Lens 3 — Customer History:**")
            for item in lenses.get("customer") or ["No prior history for this buyer."]:
                st.write(f"- {item}")
            st.markdown("**Tier 1 — Ongoing Ticket Chats (`open_chat`, context only):**")
            for item in out.get("open_chats") or ["No prior open chats for this buyer."]:
                st.write(f"- {item}")


# --- HEADER ---
st.title("ResolveLoop AI — Self-Improving E-Commerce Refund Agent")
st.caption("2-tier Hindsight memory: tracks ongoing follow-up chats separately from verified lessons and the Living Playbook.")

tab_desk, tab_bench, tab_playbook = st.tabs([
    "1. Live Claim Desk",
    "2. 6-Claim Replay Benchmark",
    "3. Living Playbook & Efficiency",
])

# ==========================================
# TAB 1: LIVE CLAIM DESK
# ==========================================
with tab_desk:
    left_col, right_col = st.columns([1, 1.35], gap="large")

    with left_col:
        with st.container(border=True):
            st.subheader("Incoming Refund Claim")
            preset_name = st.selectbox("Choose a demo scenario:", list(DEMO_PRESETS.keys()))
            p = DEMO_PRESETS[preset_name]
            k_tag = preset_name[:2]

            r1, r2 = st.columns(2)
            order_id = r1.text_input("Order ID", value=p["order_id"], key=f"ord_{k_tag}")
            customer = r2.text_input("Customer Name", value=p["customer"], key=f"cust_{k_tag}")

            r3, r4 = st.columns(2)
            item = r3.text_input("Product", value=p["item"], key=f"item_{k_tag}")
            batch = r4.text_input("Batch Code", value=p["batch"], key=f"batch_{k_tag}")

            r5, r6, r7 = st.columns(3)
            days = r5.number_input("Days Since Delivery", min_value=0, max_value=90, value=int(p["days_since_delivery"]), key=f"days_{k_tag}")
            value = r6.number_input("Order Value ($)", min_value=1, max_value=5000, value=int(p["value"]), key=f"val_{k_tag}")
            courier = r7.text_input("Courier / Zone", value=p["courier"], key=f"cour_{k_tag}")

            message = st.text_area("Customer Complaint", value=p["message"], height=95, key=f"msg_{k_tag}")

            claim = {
                "order_id": order_id,
                "customer": customer,
                "item": item,
                "batch": batch,
                "days_since_delivery": int(days),
                "courier": courier,
                "value": int(value),
                "message": message,
            }

            auto_save_chat = st.toggle("Auto-save ticket to Tier 1 (for follow-up chats)", value=True)

            b1, b2 = st.columns(2)
            run_learned = b1.button("Evaluate (Memory ON)", type="primary", use_container_width=True)
            run_compare = b2.button("Compare OFF vs. ON", use_container_width=True)

    with right_col:
        if run_learned:
            try:
                with st.spinner("Searching Tier 2 lessons + Tier 1 chats & deciding..."):
                    out = evaluate_claim(
                        claim,
                        use_memory=True,
                        save_chat=auto_save_chat,
                        hindsight_key=hindsight_input,
                        groq_key=groq_input,
                    )
                st.session_state["desk_mode"] = "single"
                st.session_state["desk_claim"] = claim
                st.session_state["desk_learned"] = out
                st.session_state.pop("last_feedback", None)
            except Exception as e:
                st.error(str(e))

        if run_compare:
            try:
                with st.spinner("Comparing Cold AI (OFF) vs. ResolveLoop AI (ON)..."):
                    cold_out = evaluate_claim(
                        claim,
                        use_memory=False,
                        save_chat=False,
                        hindsight_key=hindsight_input,
                        groq_key=groq_input,
                    )
                    mem_out = evaluate_claim(
                        claim,
                        use_memory=True,
                        save_chat=False,
                        hindsight_key=hindsight_input,
                        groq_key=groq_input,
                    )
                st.session_state["desk_mode"] = "compare"
                st.session_state["desk_claim"] = claim
                st.session_state["desk_cold"] = cold_out
                st.session_state["desk_learned"] = mem_out
                st.session_state.pop("last_feedback", None)
            except Exception as e:
                st.error(str(e))

        desk_mode = st.session_state.get("desk_mode")
        if desk_mode == "single" and "desk_learned" in st.session_state:
            render_decision_card(st.session_state["desk_learned"], memory_enabled=True)
        elif desk_mode == "compare" and "desk_cold" in st.session_state:
            c_off, c_on = st.columns(2)
            with c_off:
                render_decision_card(st.session_state["desk_cold"], memory_enabled=False)
            with c_on:
                render_decision_card(st.session_state["desk_learned"], memory_enabled=True)
        else:
            with st.container(border=True):
                st.info(
                    "Pick any scenario on the left and click **Evaluate (Memory ON)** or "
                    "**Compare OFF vs. ON**. Use Scenarios **1 & 2 (Earbuds Batch #E9)** to demo "
                    "a live mistake turning into instant learning."
                )

        # --- CLOSED-LOOP OUTCOME FEEDBACK ---
        if "desk_learned" in st.session_state and "desk_claim" in st.session_state:
            active_claim = st.session_state["desk_claim"]
            active_decision = st.session_state["desk_learned"]["decision"]

            st.divider()
            st.subheader("Close the Loop — Did the Agent Make the Right Call?")

            fb1, fb2 = st.columns([1, 2])
            if fb1.button("Good Call (Reinforce)", use_container_width=True):
                try:
                    with st.spinner("Distilling lesson & updating Playbook..."):
                        fb_res = record_outcome_feedback(
                            claim=active_claim,
                            decision_made=active_decision,
                            outcome_type="GOOD_CALL",
                            correct_decision=active_decision,
                            manager_note="Outcome verified as correct by store manager.",
                            dollar_impact=active_claim["value"],
                            hindsight_key=hindsight_input,
                            groq_key=groq_input,
                        )
                    st.session_state["last_feedback"] = fb_res
                except Exception as e:
                    st.error(str(e))

            with fb2.expander("Wrong Call — Teach Agent From Mistake", expanded=False):
                with st.form("wrong_call_form"):
                    fc1, fc2 = st.columns(2)
                    correct_action = fc1.selectbox(
                        "What should it have chosen?",
                        VALID_DECISIONS,
                        index=1,
                    )
                    loss_usd = fc2.number_input(
                        "Real cost of mistake ($)",
                        min_value=1,
                        max_value=5000,
                        value=int(active_claim["value"]),
                    )
                    mgr_note = st.text_input(
                        "Why was this call wrong?",
                        value=f"Confirmed issue on {active_claim['batch']}; denying caused a chargeback/loss.",
                    )
                    submit_wrong = st.form_submit_button("Save Mistake & Refresh Playbook", type="primary")
                if submit_wrong:
                    try:
                        with st.spinner("Compressing mistake into Lesson Record & running reflect()..."):
                            fb_res = record_outcome_feedback(
                                claim=active_claim,
                                decision_made=active_decision,
                                outcome_type="WRONG_CALL",
                                correct_decision=correct_action,
                                manager_note=mgr_note,
                                dollar_impact=int(loss_usd),
                                hindsight_key=hindsight_input,
                                groq_key=groq_input,
                            )
                        st.session_state["last_feedback"] = fb_res
                    except Exception as e:
                        st.error(str(e))

            if "last_feedback" in st.session_state:
                fb = st.session_state["last_feedback"]
                st.success(
                    f"Saved to Tier 2 & refreshed Living Playbook "
                    f"(compressed {fb['raw_chars']} -> {fb['distilled_chars']} chars, {fb['compression_pct']}% smaller)."
                )
                st.code(fb["lesson"], language="text")


# ==========================================
# TAB 2: 6-CLAIM REPLAY BENCHMARK
# ==========================================
with tab_bench:
    st.subheader("Live Before vs. After Benchmark (6 Test Claims)")
    st.caption(
        "Simulated store dataset. Runs each claim live through Groq twice—once with Memory OFF (Cold AI) "
        "and once with Hindsight Memory ON (Tier 1 auto-save disabled so test runs stay clean)—to measure "
        "accuracy and estimated dollar value protected."
    )

    if st.button("Run Live 6-Claim Benchmark", type="primary"):
        rows = []
        cold_correct = 0
        mem_correct = 0
        cold_saved = 0
        mem_saved = 0
        prog = st.progress(0, text="Starting benchmark...")

        try:
            for idx, b_claim in enumerate(BENCHMARK_CLAIMS, start=1):
                prog.progress(
                    (idx - 1) / len(BENCHMARK_CLAIMS),
                    text=f"Evaluating claim {idx}/{len(BENCHMARK_CLAIMS)}: {b_claim['order_id']} ({b_claim['scenario']})...",
                )
                c_out = evaluate_claim(
                    b_claim,
                    use_memory=False,
                    save_chat=False,
                    hindsight_key=hindsight_input,
                    groq_key=groq_input,
                )
                m_out = evaluate_claim(
                    b_claim,
                    use_memory=True,
                    save_chat=False,
                    hindsight_key=hindsight_input,
                    groq_key=groq_input,
                )

                c_ok = c_out["decision"] == b_claim["expected"]
                m_ok = m_out["decision"] == b_claim["expected"]
                if c_ok:
                    cold_correct += 1
                    cold_saved += b_claim["stakes_usd"]
                if m_ok:
                    mem_correct += 1
                    mem_saved += b_claim["stakes_usd"]

                rows.append({
                    "Order": b_claim["order_id"],
                    "Scenario": b_claim["scenario"],
                    "Expected": b_claim["expected"],
                    "Cold AI (OFF)": f"{c_out['decision']} ({'OK' if c_ok else 'MISS'})",
                    "ResolveLoop (ON)": f"{m_out['decision']} ({'OK' if m_ok else 'MISS'})",
                    "Stakes ($)": f"${b_claim['stakes_usd']}",
                    "Cited Lesson": m_out["cited_lesson"],
                })

            prog.progress(1.0, text="Benchmark complete!")
            st.session_state["bench_results"] = {
                "rows": rows,
                "cold_correct": cold_correct,
                "mem_correct": mem_correct,
                "cold_saved": cold_saved,
                "mem_saved": mem_saved,
                "total": len(BENCHMARK_CLAIMS),
            }
        except Exception as e:
            st.error(str(e))

    if "bench_results" in st.session_state:
        br = st.session_state["bench_results"]
        total = br["total"]
        cold_pct = round((br["cold_correct"] / total) * 100, 1)
        mem_pct = round((br["mem_correct"] / total) * 100, 1)
        saved_delta = br["mem_saved"] - br["cold_saved"]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Cold AI Accuracy", f"{br['cold_correct']}/{total} ({cold_pct}%)")
        m2.metric("ResolveLoop Accuracy", f"{br['mem_correct']}/{total} ({mem_pct}%)", delta=f"{round(mem_pct - cold_pct, 1)}%")
        m3.metric("Cold AI Protected", f"${br['cold_saved']}")
        m4.metric("ResolveLoop Protected", f"${br['mem_saved']}", delta=f"+${saved_delta}" if saved_delta >= 0 else f"${saved_delta}")

        ch1, ch2 = st.columns(2)
        with ch1:
            st.markdown("**Accuracy (%)**")
            acc_df = pd.DataFrame({
                "Mode": ["Cold AI (OFF)", "ResolveLoop AI (ON)"],
                "Accuracy %": [cold_pct, mem_pct],
            }).set_index("Mode")
            st.bar_chart(acc_df)
        with ch2:
            st.markdown("**Estimated Value Protected ($)**")
            val_df = pd.DataFrame({
                "Mode": ["Cold AI (OFF)", "ResolveLoop AI (ON)"],
                "Value Protected ($)": [br["cold_saved"], br["mem_saved"]],
            }).set_index("Mode")
            st.bar_chart(val_df)

        st.dataframe(pd.DataFrame(br["rows"]), use_container_width=True, hide_index=True)


# ==========================================
# TAB 3: LIVING PLAYBOOK & EFFICIENCY
# ==========================================
with tab_playbook:
    st.subheader("Living Refund Playbook (Event-Triggered `reflect()` on Tier 2 Only)")
    st.caption("Tier 1 open chats never enter this Playbook. Rebuilt only when verified feedback is saved or manually refreshed.")

    pb_text, pb_updated, pb_source = get_cached_playbook(hindsight_key=hindsight_input, auto_init=False)
    stats = get_efficiency_stats()

    s1, s2, s3, s4, s5 = st.columns(5)
    s1.metric("Tier 2 Lessons", stats["lessons_saved"])
    s2.metric("Avg Compression", f"{stats['compression_pct']}%")
    s3.metric("reflect() Calls", stats["reflect_calls"])
    s4.metric("Cache Hits", stats["reflect_cache_hits"])
    s5.metric("Tier 1 Open Chats", stats["open_chats_saved"])

    with st.container(border=True):
        if pb_text:
            st.caption(f"Last updated: {pb_updated} · Status: {pb_source}")
            st.markdown(pb_text)
        else:
            st.info("No cached playbook yet. Click **Load 8 Historical Lessons** or **Refresh Living Playbook** in the sidebar.")

    bc1, bc2 = st.columns(2)
    if bc1.button("Rebuild Playbook Now (reflect())", use_container_width=True):
        try:
            with st.spinner("Synthesizing rules across Tier 2 Hindsight bank..."):
                refresh_playbook(hindsight_key=hindsight_input)
            st.rerun()
        except Exception as e:
            st.error(str(e))
    if bc2.button("Reset Local Cache & Counters", use_container_width=True):
        reset_local_cache()
        st.rerun()