from soc_engine import SEED_LESSONS, retain_prebuilt_lesson, refresh_playbook

if __name__ == "__main__":
    print(f"Seeding {len(SEED_LESSONS)} distilled store lessons into Hindsight...")
    for idx, (ctx, text) in enumerate(SEED_LESSONS, start=1):
        retain_prebuilt_lesson(lesson_text=text, context_tag=ctx)
        print(f"  [{idx}/{len(SEED_LESSONS)}] Saved ({ctx})")
    print("Building initial Living Refund Playbook via reflect()...")
    pb = refresh_playbook()
    print(f"Done! Playbook updated at {pb['updated_at']}.")