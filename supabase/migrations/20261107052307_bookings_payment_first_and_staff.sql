create table public.staff (email text primary key check (email = lower(email)));
alter table public.staff enable row level security;
insert into public.staff (email) values ('doctoranantkapoor@gmail.com');

create or replace function public.is_staff() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.staff where email = lower(coalesce(auth.jwt() ->> 'email', '')));
$$;
revoke execute on function public.is_staff() from public, anon;
grant execute on function public.is_staff() to authenticated;

create policy "staff read staff list" on public.staff for select to authenticated using (public.is_staff());
create policy "owner adds staff" on public.staff for insert to authenticated with check ((select auth.jwt() ->> 'email') = 'doctoranantkapoor@gmail.com');
create policy "owner removes staff" on public.staff for delete to authenticated using ((select auth.jwt() ->> 'email') = 'doctoranantkapoor@gmail.com');

create table public.bookings (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  patient_name text,
  kind text not null check (kind in ('video','appointment')),
  doctor text not null,
  starts_at timestamptz not null,
  amount int not null check (amount in (900, 1000, 1200)),
  utr text check (utr is null or utr ~ '^[A-Za-z0-9]{8,30}$'),
  status text not null default 'awaiting_payment' check (status in ('awaiting_payment','awaiting_confirmation','confirmed','cancelled')),
  room text check (room is null or room ~ '^[A-Za-z0-9_-]{12}$'),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create unique index bookings_utr_unique on public.bookings (upper(utr)) where utr is not null;
create index bookings_user_idx on public.bookings (user_id, starts_at);
create index bookings_status_idx on public.bookings (status, starts_at);
alter table public.bookings enable row level security;

create policy "patient or staff reads" on public.bookings for select to authenticated
  using (user_id = (select auth.uid()) or public.is_staff());
create policy "patient creates unpaid booking" on public.bookings for insert to authenticated
  with check (user_id = (select auth.uid()) and status = 'awaiting_payment' and utr is null);
create policy "patient updates own" on public.bookings for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy "staff updates any" on public.bookings for update to authenticated
  using (public.is_staff()) with check (public.is_staff());

create or replace function public.bookings_guard() returns trigger
language plpgsql set search_path = public as $$
begin
  new.updated_at := now();
  if public.is_staff() then return new; end if;
  if new.user_id <> old.user_id or new.amount <> old.amount or new.kind <> old.kind or new.doctor <> old.doctor or new.room is distinct from old.room then
    raise exception 'That change is not allowed';
  end if;
  if new.status = 'confirmed' and old.status <> 'confirmed' then
    raise exception 'Only reception can confirm a payment';
  end if;
  if old.status = 'cancelled' and new.status <> 'cancelled' then
    raise exception 'This booking is cancelled';
  end if;
  if new.status = 'awaiting_confirmation' and old.status not in ('awaiting_payment','awaiting_confirmation') then
    raise exception 'That change is not allowed';
  end if;
  if new.status = 'awaiting_payment' and old.status <> 'awaiting_payment' then
    raise exception 'That change is not allowed';
  end if;
  if old.status = 'confirmed' and new.utr is distinct from old.utr then
    raise exception 'That change is not allowed';
  end if;
  return new;
end $$;
create trigger bookings_guard_trg before update on public.bookings for each row execute function public.bookings_guard();