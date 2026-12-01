-- Only signed-in patients need to count their own waiting doctor checks.
revoke execute on function public.dc_open_count() from public, anon;
grant execute on function public.dc_open_count() to authenticated;
