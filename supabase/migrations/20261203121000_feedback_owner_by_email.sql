-- The feedback owner rule pointed at a fixed account id that no longer exists in auth.users, so nobody
-- could read patients' feedback / contact messages. Use Dr. Anant's sign-in email instead (the same
-- owner email as the app_reports policies; read from there so it is not repeated in this file).
do $$
declare owner_email text;
begin
  select substring(qual from '''([^'']+@[^'']+)''') into owner_email
    from pg_policies where schemaname = 'public' and tablename = 'app_reports'
     and policyname = 'owner updates reports';
  if owner_email is null then
    raise exception 'owner email not found in app_reports policy';
  end if;
  execute format('alter policy "feedback owner update" on public.feedback '
                 'using (((select auth.jwt()) ->> ''email'') = %1$L) '
                 'with check (((select auth.jwt()) ->> ''email'') = %1$L)', owner_email);
  execute format('alter policy "feedback read own or owner" on public.feedback '
                 'using (user_id = (select auth.uid()) or ((select auth.jwt()) ->> ''email'') = %L)', owner_email);
end $$;
