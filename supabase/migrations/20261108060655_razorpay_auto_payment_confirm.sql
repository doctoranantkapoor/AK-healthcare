-- NOTE: the real hash value is redacted here because this repo is public; it lives only in the database.
alter table public.bookings add column if not exists pay_id text, add column if not exists pay_order_id text, add column if not exists paid_at timestamptz;
create unique index if not exists bookings_pay_id_key on public.bookings (pay_id) where pay_id is not null;

create table if not exists public.app_secret (name text primary key, hash text not null);
alter table public.app_secret enable row level security;
revoke all on public.app_secret from anon, authenticated;
insert into public.app_secret(name, hash) values ('pay', '<sha256 hex of APP_PAY_SECRET>')
  on conflict (name) do update set hash = excluded.hash;

create or replace function public.bookings_guard() returns trigger language plpgsql set search_path to 'public' as $f$
begin
  new.updated_at := now();
  if current_setting('app.pay_ok', true) = 'on' then return new; end if;
  if public.is_staff() then return new; end if;
  if new.user_id <> old.user_id or new.amount <> old.amount or new.kind <> old.kind or new.doctor <> old.doctor or new.room is distinct from old.room
     or new.pay_id is distinct from old.pay_id or new.pay_order_id is distinct from old.pay_order_id or new.paid_at is distinct from old.paid_at then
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

create or replace function public.pay_confirm(p_booking bigint, p_pay_id text, p_order text, p_secret text)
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
  perform set_config('app.pay_ok', 'on', true);
  update public.bookings set status = 'confirmed', pay_id = p_pay_id, pay_order_id = p_order, paid_at = now() where id = p_booking;
  perform set_config('app.pay_ok', 'off', true);
  return 'ok';
end $f$;
revoke all on function public.pay_confirm(bigint, text, text, text) from public;
grant execute on function public.pay_confirm(bigint, text, text, text) to anon, authenticated;