#!/usr/bin/env python3
"""
GOBOX: genera UNA migración que instala wacrm dentro del schema `wacrm`
del proyecto Supabase compartido con la plataforma GOBOX, sin tocar `public`.

Uso:
  python3 scripts/gobox/build-wacrm-migration.py <salida.sql> [--desde NNN]

Transformaciones (todas verificadas al final; si algo queda apuntando a
public, el script falla y no escribe nada):
  - public.x                       -> wacrm.x
  - SCHEMA public                  -> SCHEMA wacrm   (grants / default privileges)
  - schemaname = 'public'          -> 'wacrm'
  - search_path = public           -> wacrm, extensions
  - trigger on_auth_user_created   -> wacrm_on_auth_user_created, y solo se
                                      dispara si raw_user_meta_data->>'app' = 'wacrm'
  - buckets avatars / flow-media / chat-media -> wacrm-avatars / ...
  - políticas sobre storage.objects -> nombre con prefijo "wacrm: "
  - publicación realtime            -> tablas calificadas wacrm.x
"""
import re, sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
MIG = ROOT / "supabase" / "migrations"
BUCKETS = ("avatars", "flow-media", "chat-media")

def transform(sql: str) -> str:
    s = sql
    s = re.sub(r"\bpublic\.", "wacrm.", s, flags=re.I)
    s = re.sub(r"\bSCHEMA\s+public\b", "SCHEMA wacrm", s, flags=re.I)
    s = re.sub(r"schemaname\s*=\s*'public'", "schemaname = 'wacrm'", s, flags=re.I)
    s = re.sub(r"(search_path\s*(?:=|TO)\s*)public\b(?!\s*,)", r"\1wacrm, extensions", s, flags=re.I)
    # Trigger en auth.users: nombre propio + condición
    s = re.sub(r"\bon_auth_user_created\b", "wacrm_on_auth_user_created", s)
    s = re.sub(
        r"(CREATE\s+TRIGGER\s+wacrm_on_auth_user_created\s+AFTER\s+INSERT\s+ON\s+auth\.users\s+FOR\s+EACH\s+ROW)\s+(EXECUTE)",
        r"\1\n  WHEN (NEW.raw_user_meta_data->>'app' = 'wacrm')\n  \2", s, flags=re.I)
    # Buckets
    s = re.sub(r"(?<![\w-])(%s)(?![\w-])" % "|".join(map(re.escape, BUCKETS)), r"wacrm-\1", s)
    # Políticas de storage.objects con prefijo
    s = re.sub(r'(POLICY\s+(?:IF\s+EXISTS\s+)?)"([^"]+)"(\s+ON\s+storage\.objects)',
               lambda m: m.group(1) + '"' + (m.group(2) if m.group(2).startswith("wacrm: ") else "wacrm: " + m.group(2)) + '"' + m.group(3),
               s, flags=re.I)
    # Extensiones siempre en el schema extensions (estándar de Supabase)
    s = re.sub(r"(CREATE\s+EXTENSION\s+IF\s+NOT\s+EXISTS\s+(\"[^\"]+\"|\w+))\s*;", r"\1 WITH SCHEMA extensions;", s, flags=re.I)
    # Realtime
    s = re.sub(r"(ADD\s+TABLE\s+)(?!wacrm\.)(\w+)", r"\1wacrm.\2", s, flags=re.I)
    s = re.sub(r"(pubname\s*=\s*'supabase_realtime'\s+AND\s+)(tablename\s*=)", r"\1schemaname = 'wacrm' AND \2", s, flags=re.I)
    # GOBOX: el Auth es compartido. El backfill de account-sharing (mig. 017)
    # crea un perfil/cuenta por cada fila de auth.users; sin filtro daría de
    # alta a TODOS los usuarios de la plataforma GOBOX. Lo acotamos a los
    # usuarios de wacrm (app='wacrm'), igual que el trigger de alta.
    s = re.sub(
        r"(FROM\s+auth\.users\s+u\s+)WHERE(\s+NOT\s+EXISTS\s*\(\s*SELECT\s+1\s+FROM\s+wacrm\.profiles\s+p\s+WHERE\s+p\.user_id\s*=\s*u\.id\s*\))",
        r"\1WHERE (u.raw_user_meta_data->>'app') = 'wacrm' AND\2",
        s, flags=re.I)
    return s

HEADER = """-- =====================================================================
-- wacrm (fork GOBOX) instalado en el schema `wacrm`.
-- GENERADO por gobox-wacrm/scripts/gobox/build-wacrm-migration.py
-- a partir de las migraciones de wacrm {rango}. No editar a mano:
-- volver a generar.
-- No modifica objetos del schema public.
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS wacrm;
GRANT USAGE ON SCHEMA wacrm TO anon, authenticated, service_role;

-- Mismo comportamiento que Supabase aplica en public para objetos nuevos;
-- los REVOKE de las migraciones de wacrm se aplican después.
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA wacrm GRANT ALL ON TABLES TO anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA wacrm GRANT ALL ON SEQUENCES TO anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA wacrm GRANT ALL ON FUNCTIONS TO anon, authenticated, service_role;

SET search_path = wacrm, extensions;
"""

FOOTER = """
-- =====================================================================
-- GOBOX: toda función de wacrm sin search_path fijo queda anclada a wacrm,
-- para que nunca resuelva tablas del schema public.
-- =====================================================================
DO $gobox$
DECLARE r record;
BEGIN
  FOR r IN
    SELECT p.oid::regprocedure AS sig
    FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'wacrm' AND p.prokind = 'f'
      AND NOT EXISTS (SELECT 1 FROM unnest(coalesce(p.proconfig, '{}')) c WHERE c LIKE 'search_path=%')
  LOOP
    EXECUTE format('ALTER FUNCTION %s SET search_path = wacrm, extensions', r.sig);
  END LOOP;
END
$gobox$;

RESET search_path;
"""

def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    out = pathlib.Path(sys.argv[1])
    desde = None
    if "--desde" in sys.argv:
        desde = sys.argv[sys.argv.index("--desde") + 1]
    files = sorted(MIG.glob("*.sql"))
    if desde:
        files = [f for f in files if f.name[:3] >= desde]
    parts = []
    for f in files:
        parts.append(f"\n-- ---------------------------------------------------------------\n-- {f.name}\n-- ---------------------------------------------------------------\n")
        parts.append(transform(f.read_text()))
    body = "".join(parts)

    # Verificaciones: nada debe seguir apuntando a public
    problemas = []
    for i, line in enumerate(body.splitlines(), 1):
        code = line.split("--", 1)[0]
        if re.search(r"\bpublic\.", code, re.I): problemas.append((i, line.strip()))
        if re.search(r"\bSCHEMA\s+public\b", code, re.I): problemas.append((i, line.strip()))
    # Triggers sobre auth.users: solo los de wacrm, y siempre condicionados
    for m in re.finditer(r"(CREATE|DROP)\s+TRIGGER\s+(?:IF\s+EXISTS\s+)?(\w+)([^;]*?)\bON\s+auth\.users([^;]*);", body, re.I):
        nombre, resto = m.group(2), m.group(4)
        if nombre != "wacrm_on_auth_user_created":
            problemas.append(("trigger", f"trigger ajeno en auth.users: {nombre}"))
        if m.group(1).upper() == "CREATE" and "raw_user_meta_data->>'app' = 'wacrm'" not in resto:
            problemas.append(("trigger", "trigger en auth.users sin condición app=wacrm"))
    for m in re.finditer(r'POLICY\s+(?:IF\s+EXISTS\s+)?"([^"]+)"\s+ON\s+storage\.objects', body, re.I):
        if not m.group(1).startswith("wacrm: "):
            problemas.append(("storage", m.group(1)))
    if problemas:
        for p in problemas[:40]: print("PROBLEMA", p)
        sys.exit("Abortado: quedan referencias a public.")

    rango = f"{files[0].name} .. {files[-1].name} ({len(files)} archivos)"
    out.write_text(HEADER.format(rango=rango) + body + FOOTER)
    print(f"OK -> {out} | {rango} | {len(body.splitlines())} líneas")

if __name__ == "__main__":
    main()
