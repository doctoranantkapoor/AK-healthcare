drop policy if exists "owner adds staff" on public.staff;
drop policy if exists "owner removes staff" on public.staff;
create policy "owner adds staff" on public.staff for insert to authenticated
  with check (((select auth.jwt() ->> 'email')) in ('doctoranantkapoor@gmail.com','doctorsiddarthkapoor@gmail.com'));
create policy "owner removes staff" on public.staff for delete to authenticated
  using (((select auth.jwt() ->> 'email')) in ('doctoranantkapoor@gmail.com','doctorsiddarthkapoor@gmail.com'));