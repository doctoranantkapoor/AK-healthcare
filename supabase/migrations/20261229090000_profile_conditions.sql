-- Improvement run 2026-12-29: "Medical conditions" on the emergency card (Apple Medical ID and Android emergency
-- information list long-term illnesses next to allergies). The patient types them on Me -> My personal details.
-- profiles already has own-row RLS (read, insert, update only where user_id = auth.uid()); no new grants needed.
alter table public.profiles
  add column if not exists conditions text
  check (conditions is null or char_length(conditions) between 1 and 300);
