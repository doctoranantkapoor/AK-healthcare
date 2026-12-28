-- report_rx_put is called only by the app's server with a signed-in patient's token (it also checks the server secret),
-- so signed-out visitors don't need it. Supabase gives new functions to anon directly, so "from public" was not enough.
revoke execute on function public.report_rx_put(text, bigint, jsonb, text) from anon;
