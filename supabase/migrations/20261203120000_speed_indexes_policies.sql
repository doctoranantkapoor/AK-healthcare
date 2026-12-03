-- Speed fixes from Supabase's performance advisor (2026-12-03). Same rules as before, just faster.

-- 1. Indexes for foreign keys that had none (faster joins and deletes).
create index if not exists call_guests_user_id_idx    on public.call_guests (user_id);
create index if not exists call_links_from_guest_idx  on public.call_links (from_guest);
create index if not exists call_links_to_guest_idx    on public.call_links (to_guest);
create index if not exists calls_answered_by_idx      on public.calls (answered_by);
create index if not exists calls_patient_id_idx       on public.calls (patient_id);
create index if not exists feedback_user_id_idx       on public.feedback (user_id);
create index if not exists push_subs_user_id_idx      on public.push_subs (user_id);
create index if not exists visit_arrivals_user_id_idx on public.visit_arrivals (user_id);
create index if not exists visit_intake_user_id_idx   on public.visit_intake (user_id);
create index if not exists visit_ratings_user_id_idx  on public.visit_ratings (user_id);

-- 2. Feedback policies: (select auth.uid()) is worked out once per query, not once per row.
alter policy "feedback insert own" on public.feedback
  with check (user_id = (select auth.uid()));
alter policy "feedback owner update" on public.feedback
  using ((select auth.uid()) = '6ed2a32e-3e8a-40df-b46a-7684a1badaca'::uuid)
  with check ((select auth.uid()) = '6ed2a32e-3e8a-40df-b46a-7684a1badaca'::uuid);
alter policy "feedback read own or owner" on public.feedback
  using (user_id = (select auth.uid()) or (select auth.uid()) = '6ed2a32e-3e8a-40df-b46a-7684a1badaca'::uuid);

-- 3. App report policies: same owner email as before, read from the current policy so it is not
--    repeated here; only the shape changes to ((select auth.jwt()) ->> 'email').
do $$
declare owner_email text;
begin
  select substring(qual from '''([^'']+@[^'']+)''') into owner_email
    from pg_policies where schemaname = 'public' and tablename = 'app_reports'
     and policyname = 'owner updates reports';
  if owner_email is null then
    raise exception 'owner email not found in app_reports policy';
  end if;
  execute format('alter policy "owner updates reports" on public.app_reports '
                 'using (((select auth.jwt()) ->> ''email'') = %1$L) '
                 'with check (((select auth.jwt()) ->> ''email'') = %1$L)', owner_email);
  execute format('alter policy "read own or owner reads all" on public.app_reports '
                 'using (user_id = (select auth.uid()) or ((select auth.jwt()) ->> ''email'') = %L)', owner_email);
end $$;
