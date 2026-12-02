-- One-time agreement before a patient uses the AI features (owner's request 2026-12-02: a patient must never be able to
-- blame the doctor because "the app told me to take this medicine").
-- The patient ticks: the AI gives general information, not a doctor's advice; they will not take, stop or change any
-- medicine, or give one to a child, because of it; for medicines they ask their doctor, in an emergency they call 112.
-- The database stamps who and when (the patient can send only the version number), and rows can't be changed or
-- deleted by the patient. The owners can read them in case of a dispute. A new wording gets a new version number.
create table public.ai_agreements (
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  version smallint not null check (version between 1 and 100),
  agreed_at timestamptz not null default now(),
  primary key (user_id, version)
);

alter table public.ai_agreements enable row level security;

revoke all on public.ai_agreements from anon, authenticated;
grant select on public.ai_agreements to authenticated;
grant insert (version) on public.ai_agreements to authenticated;

create policy "patient reads own agreement, owners read all" on public.ai_agreements
  for select to authenticated using (user_id = (select auth.uid()) or (select public.is_owner()));
create policy "patient records own agreement" on public.ai_agreements
  for insert to authenticated with check (user_id = (select auth.uid()));
