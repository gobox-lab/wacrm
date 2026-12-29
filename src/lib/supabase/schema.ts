/**
 * GOBOX: wacrm vive en el schema `wacrm` del proyecto Supabase compartido
 * con la plataforma GOBOX (ver scripts/gobox/build-wacrm-migration.py).
 * Todos los clientes de Supabase de la app deben usar este schema.
 *
 * El tipo se declara como 'public' a propósito: la app no usa tipos
 * generados de la base (Database = any), y así los clientes conservan el
 * mismo tipo SupabaseClient<any, 'public'> que espera el código de wacrm.
 * En tiempo de ejecución el valor es 'wacrm'.
 */
export const DB_SCHEMA = (process.env.NEXT_PUBLIC_SUPABASE_DB_SCHEMA ||
  'wacrm') as 'public'
