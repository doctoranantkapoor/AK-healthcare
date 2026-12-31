#!/bin/bash
# Runs every test on a fresh fake backend (no real database, test accounts only). Usage: tests/run_all.sh [--no-crawl]
cd "$(dirname "$0")"
fail=0
run() {  # run <env> <test file>
  env $1 ./start_more.sh > /dev/null || { echo "harness did not start"; tail -20 srv_more.log; exit 1; }
  out=$(python3 "$2" 2>&1 | tail -1); echo "$2: $out"
  case "$out" in *" 0 failed"*) ;; *) fail=1 ;; esac
}
run "NEWF=1" test_plus.py
run "NEWF=1" test_lock.py
run "NEWF=1" test_well.py
run "NEWF=1" test_refs.py
run "NEWF=1" test_owners.py
run "EXTRA=1 NEWF=1" test_chatshare.py
run "MEMB=1 NEWF=1" test_member.py
run "NEWF=1" test_pw.py
run "NEWF=1" test_organized.py
run "NEWF=1" test_store.py
run "NEWF=1" test_feedback.py
run "NEWF=1" test_care.py
run "NEWF=1" test_world.py
run "NEWF=1" test_place.py
run "NEWF=1" test_lang.py
run "NEWF=1" test_shops.py
run "NEWF=1" test_hisimple.py
run "NEWF=1" test_fees.py
run "MEMB=1 NEWF=1" test_slots.py
run "NEWF=1" test_stars.py
run "NEWF=1" test_alarm.py
run "NEWF=1" test_colours.py
run "NEWF=1" test_clinic.py
run "NEWF=1" test_scans.py
run "NEWF=1" test_come.py
run "NEWF=1" test_paylater.py
run "NEWF=1" test_ready.py
run "NEWF=1" test_photo.py
run "NEWF=1" test_bklist.py
run "NEWF=1" test_bkchange.py
run "NEWF=1" test_find.py
run "NEWF=1" test_medcal.py
run "NEWF=1" test_bkcheck.py
run "NEWF=1" test_calltest.py
run "NEWF=1" test_vcfix.py
run "NEWF=1" test_medtoday.py
run "NEWF=1" test_pad.py
run "NEWF=1" test_rxfull.py
run "NEWF=1" test_papers.py
run "NEWF=1" test_paperfix.py
run "NEWF=1" test_voice.py
run "NEWF=1" test_daily.py
run "NEWF=1" test_famedit.py
run "NEWF=1" test_conds.py
run "NEWF=1" test_scanprep.py
run "NEWF=1" test_lab.py
run "NEWF=1" test_signin.py
run "NEWF=1" test_account.py
run "NEWF=1" test_notif.py
run "NEWF=1" test_ownerrx.py
run "NEWF=1 CLOSED=1" test_sunday.py
run "NEWF=1" test_symcheck.py
run "NEWF=1" test_chkhist.py
run "NEWF=1" test_hindi17.py
run "NEWF=1" test_rxcopy.py
run "NEWF=1" test_public.py
if [ "$1" != "--no-crawl" ]; then
  NEWF=1 ./start_more.sh > /dev/null
  # 2,668 pages took ~610 s on 15 Dec, so the limit is 900 s
  out=$(timeout 900 node crawl.js 2>&1 | tail -1); echo "crawl.js: $out"
  case "$out" in *"problems: 0"*) ;; *) fail=1 ;; esac
fi
n=$(grep -c Traceback srv_more.log); echo "server errors in the last run: $n"; [ "$n" = 0 ] || fail=1
pkill -f "^python3 harness.py"
[ $fail = 0 ] && echo "ALL PASSED" || { echo "SOME FAILED"; exit 1; }
