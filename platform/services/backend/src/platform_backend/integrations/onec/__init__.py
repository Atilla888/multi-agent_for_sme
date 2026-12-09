"""1C:Enterprise integration: CommerceML 2 packages and the standard OData interface.

Both transports are parsed into one neutral snapshot (``models``), mapped onto the
platform's products, inventory, customers and orders (``mapping``) and written by an
idempotent, tenant-scoped sync (``sync``). See ``docs/integrations/1C.md``.
"""
