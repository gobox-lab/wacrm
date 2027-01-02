# wacrm — fork GOBOX

Fork de [ArnasDon/wacrm](https://github.com/ArnasDon/wacrm) (rama `gobox`).
Reemplaza a LiveConnect y comparte el proyecto Supabase de la plataforma GOBOX.

## Qué cambia respecto a wacrm

| Tema | Cambio |
|---|---|
| Base de datos | Todo vive en el schema **`wacrm`** (no en `public`). Los clientes de Supabase usan `db: { schema: DB_SCHEMA }` (`src/lib/supabase/schema.ts`). |
| Migraciones | No se usan las de `supabase/migrations` directamente. `scripts/gobox/build-wacrm-migration.py` las transforma en **una** migración que se guarda en `gobox-proveedor/supabase/migrations`. |
| Auth | Auth compartido con GOBOX. El trigger `wacrm_on_auth_user_created` solo crea cuenta para registros hechos desde wacrm (`app = 'wacrm'` en la metadata). Los empleados se dan de alta con `wacrm.gobox_add_member(email, rol)`. |
| Storage | Buckets `wacrm-avatars`, `wacrm-flow-media`, `wacrm-chat-media`; políticas con prefijo `wacrm: `. |

Nunca se tocan objetos de `public` (tablas `crm_*`, `whatsapp_*`, etc. de GOBOX).

## Primer despliegue

1. **Migraciones** (desde `gobox-proveedor`): `supabase db push` aplica
   `20261229190000_wacrm_init.sql` y `20261229190100_wacrm_gobox_miembros.sql`.
   La migración busca el tipo `vector` en `extensions` (su `search_path` es
   `wacrm, extensions`). Si la base GOBOX tiene pgvector en `public`, moverlo
   una vez antes del push (es seguro si nada fuera de wacrm lo usa):
   `ALTER EXTENSION vector SET SCHEMA extensions;`
2. **Exponer el schema**: Supabase → Project Settings → Data API →
   *Exposed schemas* → agregar `wacrm`.
3. **Miembros** (SQL Editor):
   ```sql
   SELECT wacrm.gobox_add_member('tu-correo@...');          -- queda como owner
   SELECT wacrm.gobox_add_member('empleado@...', 'agent');
   ```
4. **Vercel** (plan Pro: el plan Hobby no permite uso comercial). Variables:
   `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`,
   `SUPABASE_SERVICE_ROLE_KEY` (los del proyecto GOBOX), `ENCRYPTION_KEY`
   (`openssl rand -hex 32`, guardarla: sin ella no se descifran los tokens),
   `META_APP_SECRET`, `NEXT_PUBLIC_SITE_URL` (dominio de wacrm),
   `NEXT_PUBLIC_APP_LOCALE=es`, opcional `NEXT_PUBLIC_SUPABASE_DB_SCHEMA=wacrm`.
5. **Auth → URL Configuration**: agregar `https://<dominio-wacrm>/**` a
   *Redirect URLs* (el *Site URL* sigue siendo el de GOBOX).
6. **Meta**: webhook de WhatsApp → `https://<dominio-wacrm>/api/whatsapp/webhook`.

## Traer actualizaciones de wacrm

```bash
git fetch upstream && git merge upstream/main
python3 scripts/gobox/build-wacrm-migration.py /tmp/wacrm_full.sql   # verifica que todo sigue limpio
```
Las migraciones nuevas de upstream (número > 074) se generan aparte con
`--desde 075` hacia un archivo nuevo en `gobox-proveedor/supabase/migrations`.
Si el script aborta, alguna migración nueva toca `public` o `auth.users`: revisar a mano.
