-- Owner's decision 2026-12-07: all feedback and problem reports go to Chandni Kapoor (an owner account, not a
-- bookable doctor). She and Dr. Anant read everyone's feedback / app reports and mark them done; everyone else
-- still sees only their own. Her account existed before this change (made 2026-12-04). The unlock rule stays.
drop policy "feedback read own or owner" on public.feedback;
create policy "feedback read own or owner" on public.feedback for select
  using (user_id = (select auth.uid())
         or (((select auth.jwt()) ->> 'email') in ('chandnikapoor.mbd@gmail.com', 'doctoranantkapoor@gmail.com')
             and (select public.lock_ok())));
drop policy "feedback owner update" on public.feedback;
create policy "feedback owner update" on public.feedback for update
  using (((select auth.jwt()) ->> 'email') in ('chandnikapoor.mbd@gmail.com', 'doctoranantkapoor@gmail.com') and (select public.lock_ok()))
  with check (((select auth.jwt()) ->> 'email') in ('chandnikapoor.mbd@gmail.com', 'doctoranantkapoor@gmail.com') and (select public.lock_ok()));
drop policy "read own or owner reads all" on public.app_reports;
create policy "read own or owner reads all" on public.app_reports for select
  using (user_id = (select auth.uid())
         or (((select auth.jwt()) ->> 'email') in ('chandnikapoor.mbd@gmail.com', 'doctoranantkapoor@gmail.com')
             and (select public.lock_ok())));
drop policy "owner updates reports" on public.app_reports;
create policy "owner updates reports" on public.app_reports for update
  using (((select auth.jwt()) ->> 'email') in ('chandnikapoor.mbd@gmail.com', 'doctoranantkapoor@gmail.com') and (select public.lock_ok()))
  with check (((select auth.jwt()) ->> 'email') in ('chandnikapoor.mbd@gmail.com', 'doctoranantkapoor@gmail.com') and (select public.lock_ok()));
