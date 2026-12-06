-- Membership (owner's plan, 2026-12-06). It stays OFF until an owner switches it on at /membership/settings.
-- One yearly payment for the account (it covers the family members booked from that account):
--   * a discount on every booking (default 15%), taken off by the database, so nobody can fake it
--   * the patient can message the doctor for longer after each appointment (default 30 days instead of 7)
--   * a Member badge
-- Also closes an older gap: a booking inserted straight into the table could carry pay_id / paid_at.

-- 1. Settings that owners change from the app. Everyone may read the membership row (prices are public).
create table public.app_settings (
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now()
);
alter table public.app_settings enable row level security;
revoke all on public.app_settings from anon, authenticated;
grant select on public.app_settings to anon, authenticated;
grant update (value) on public.app_settings to authenticated;
create policy "everyone reads public settings" on public.app_settings
  for select to anon, authenticated using (key = 'membership');
create policy "owners change settings" on public.app_settings
  for update to authenticated using (public.is_owner()) with check (public.is_owner());

create or replace function public.app_settings_check() returns trigger language plpgsql set search_path = '' as $$
declare v jsonb := new.value;
begin
  new.updated_at := now();
  if new.key = 'membership' then
    if coalesce(jsonb_typeof(v->'on'), '') <> 'boolean'
       or coalesce(jsonb_typeof(v->'price'), '') <> 'number' or coalesce(jsonb_typeof(v->'discount'), '') <> 'number'
       or coalesce(jsonb_typeof(v->'chat_days'), '') <> 'number'
       or (v->>'price')::numeric not between 99 and 99999
       or (v->>'discount')::numeric not between 0 and 50
       or (v->>'chat_days')::numeric not between 7 and 365 then
      raise exception 'Please check the membership settings: price 99 to 99999, discount 0 to 50, chat days 7 to 365.';
    end if;
    new.value := jsonb_build_object('on', (v->>'on')::boolean, 'price', round((v->>'price')::numeric)::int,
      'discount', round((v->>'discount')::numeric)::int, 'chat_days', round((v->>'chat_days')::numeric)::int);
  end if;
  return new;
end $$;
create trigger app_settings_check before insert or update on public.app_settings
  for each row execute function public.app_settings_check();
insert into public.app_settings (key, value)
  values ('membership', '{"on": false, "price": 1999, "discount": 15, "chat_days": 30}');

-- 2. Memberships. Patients never write this table: member_start() makes the unpaid row, member_confirm() (server,
--    with the payment secret) activates it after Cashfree says PAID. The row keeps the price, discount and chat days
--    it was bought with, so a later change of settings does not change a membership already paid for.
create table public.memberships (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users (id) on delete cascade,
  amount int not null,
  discount int not null check (discount between 0 and 50),
  chat_days int not null check (chat_days between 7 and 365),
  status text not null default 'awaiting_payment' check (status in ('awaiting_payment', 'active')),
  starts_at timestamptz,
  ends_at timestamptz,
  pay_id text unique,
  paid_at timestamptz,
  created_at timestamptz not null default now()
);
create index memberships_user_id_idx on public.memberships (user_id);
alter table public.memberships enable row level security;
revoke all on public.memberships from anon, authenticated;
grant select on public.memberships to authenticated;
create policy "member reads own, owners read all" on public.memberships
  for select to authenticated using (user_id = (select auth.uid()) or public.is_owner());

create or replace function public.member_start() returns json language plpgsql security definer set search_path = '' as $$
declare s jsonb; u uuid := auth.uid(); r public.memberships;
begin
  if u is null then raise exception 'Please sign in again.'; end if;
  select value into s from public.app_settings where key = 'membership';
  if s is null or not (s->>'on')::boolean then raise exception 'Membership is not available.'; end if;
  select * into r from public.memberships
    where user_id = u and status = 'awaiting_payment' and created_at > now() - interval '1 day'
      and amount = (s->>'price')::int and discount = (s->>'discount')::int and chat_days = (s->>'chat_days')::int
    order by id desc limit 1;
  if not found then
    if (select count(*) from public.memberships where user_id = u and status = 'awaiting_payment'
        and created_at > now() - interval '1 day') >= 5 then
      raise exception 'Too many tries. Please try again tomorrow.';
    end if;
    insert into public.memberships (user_id, amount, discount, chat_days)
      values (u, (s->>'price')::int, (s->>'discount')::int, (s->>'chat_days')::int) returning * into r;
  end if;
  return json_build_object('id', r.id, 'amount', r.amount);
end $$;
revoke all on function public.member_start() from public, anon;
grant execute on function public.member_start() to authenticated;

create or replace function public.member_confirm(p_id bigint, p_pay_id text, p_amount numeric, p_secret text)
returns text language plpgsql security definer set search_path = '' as $$
declare h text; r public.memberships; st timestamptz;
begin
  select hash into h from public.app_secret where name = 'pay';
  if h is null or encode(extensions.digest(coalesce(p_secret, ''), 'sha256'), 'hex') <> h then
    raise exception 'not allowed';
  end if;
  select * into r from public.memberships where id = p_id for update;
  if not found then return 'missing'; end if;
  if r.status = 'active' then return case when r.pay_id = p_pay_id then 'ok' else 'already_paid' end; end if;
  if round(coalesce(p_amount, 0)) <> r.amount then return 'bad_amount'; end if;
  -- a renewal starts when the current membership ends
  select greatest(now(), coalesce(max(ends_at), now())) into st
    from public.memberships where user_id = r.user_id and status = 'active' and ends_at > now();
  update public.memberships set status = 'active', pay_id = p_pay_id, paid_at = now(),
    starts_at = st, ends_at = st + interval '1 year' where id = p_id;
  return 'ok';
end $$;
revoke all on function public.member_confirm(bigint, text, numeric, text) from public;
grant execute on function public.member_confirm(bigint, text, numeric, text) to anon, authenticated;

-- internal helpers (not callable by patients: they take any user id)
create or replace function public.member_discount(p uuid) returns int language sql stable security definer set search_path = '' as $$
  select coalesce(max(discount), 0) from public.memberships
  where user_id = p and status = 'active' and now() >= starts_at and now() < ends_at
$$;
create or replace function public.member_chat_days(p uuid) returns int language sql stable security definer set search_path = '' as $$
  select greatest(7, coalesce(max(chat_days), 7)) from public.memberships
  where user_id = p and status = 'active' and now() >= starts_at and now() < ends_at
$$;
revoke all on function public.member_discount(uuid) from public, anon, authenticated;
revoke all on function public.member_chat_days(uuid) from public, anon, authenticated;

-- 3. Bookings: the member discount is applied by the database, and payment fields can't be sent with a new booking.
alter table public.bookings add column member_discount int not null default 0 check (member_discount between 0 and 50);

create or replace function public.bookings_insert_guard() returns trigger language plpgsql security definer set search_path = '' as $$
begin
  new.pay_id := null; new.pay_order_id := null; new.paid_at := null;
  new.member_discount := public.member_discount(new.user_id);
  if new.member_discount > 0 then
    new.amount := round(new.amount * (100 - new.member_discount) / 100.0);
  end if;
  return new;
end $$;
revoke all on function public.bookings_insert_guard() from public, anon, authenticated;
create trigger bookings_insert_guard before insert on public.bookings
  for each row execute function public.bookings_insert_guard();

alter table public.bookings drop constraint bookings_amount_check;
alter table public.bookings add constraint bookings_amount_check check (
  (kind = 'video' and doctor = 'Dr. Anil Kapoor'
    and amount in (round(1200 * (100 - member_discount) / 100.0), round(2500 * (100 - member_discount) / 100.0)))
  or (kind = 'appointment' and doctor = 'Dr. Anil Kapoor' and amount = round(1000 * (100 - member_discount) / 100.0))
  or (kind = 'appointment' and doctor = 'Dr. Siddharth Kapoor' and amount = round(900 * (100 - member_discount) / 100.0))
);

create or replace function public.bookings_guard() returns trigger language plpgsql set search_path to 'public' as $f$
begin
  new.updated_at := now();
  if current_setting('app.pay_ok', true) = 'on' then return new; end if;
  if public.is_staff() then return new; end if;
  if new.user_id <> old.user_id or new.amount <> old.amount or new.kind <> old.kind or new.doctor <> old.doctor or new.room is distinct from old.room
     or new.pay_id is distinct from old.pay_id or new.pay_order_id is distinct from old.pay_order_id or new.paid_at is distinct from old.paid_at
     or new.member_discount <> old.member_discount then
    raise exception 'That change is not allowed';
  end if;
  if new.status = 'confirmed' and old.status <> 'confirmed' then
    raise exception 'A booking is confirmed only after the payment is verified';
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
end $f$;

-- Cashfree confirmations also check that the paid amount is this booking's own amount (members pay less).
create or replace function public.pay_confirm_amount(p_booking bigint, p_pay_id text, p_order text, p_amount numeric, p_secret text)
returns text language plpgsql security definer set search_path to 'public', 'extensions' as $f$
declare h text; r record;
begin
  select hash into h from public.app_secret where name = 'pay';
  if h is null or encode(digest(coalesce(p_secret,''), 'sha256'), 'hex') <> h then
    raise exception 'not allowed';
  end if;
  select * into r from public.bookings where id = p_booking for update;
  if not found then return 'missing'; end if;
  if r.status = 'confirmed' and r.pay_id = p_pay_id then return 'ok'; end if;
  if r.status = 'cancelled' then return 'cancelled'; end if;
  if r.status = 'confirmed' then return 'already_paid'; end if;
  if round(coalesce(p_amount, 0)) <> r.amount then return 'bad_amount'; end if;
  perform set_config('app.pay_ok', 'on', true);
  update public.bookings set status = 'confirmed', pay_id = p_pay_id, pay_order_id = p_order, paid_at = now() where id = p_booking;
  perform set_config('app.pay_ok', 'off', true);
  return 'ok';
end $f$;
revoke all on function public.pay_confirm_amount(bigint, text, text, numeric, text) from public;
grant execute on function public.pay_confirm_amount(bigint, text, text, numeric, text) to anon, authenticated;

-- 4. Doctor chat: members can send messages for longer after each appointment.
create or replace function public.chat_open(p uuid, d text) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.bookings b
    where b.user_id = p and b.kind in ('appointment','video') and b.status <> 'cancelled'
      and (b.paid_at is not null or b.status = 'confirmed')
      and b.starts_at <= now() and now() <= b.starts_at + make_interval(days => public.member_chat_days(p))
      and ((d = 'anil' and b.doctor ilike '%anil%') or (d = 'sid' and b.doctor ilike '%siddharth%'))
  )
$$;
