"""Run one cycle with --once, or leave running for a daily draft/research cycle (IST)."""
import argparse, json, time
from datetime import datetime
from app import run_cycle, setting, IST

def main():
    p=argparse.ArgumentParser(); p.add_argument('--once',action='store_true'); p.add_argument('--no-research',action='store_true'); args=p.parse_args()
    if args.once:
        print(json.dumps(run_cycle(not args.no_research),ensure_ascii=False)); return
    run_at=setting('RUN_AT','08:00'); datetime.strptime(run_at,'%H:%M'); last=None
    print('Daily draft-only worker at',run_at,'IST. Keep this process running.',flush=True)
    while True:
        t=datetime.now(IST); day=t.date().isoformat()
        if t.strftime('%H:%M')>=run_at and last!=day:
            last=day; print(json.dumps(run_cycle(not args.no_research),ensure_ascii=False),flush=True)
        time.sleep(30)
if __name__=='__main__': main()
