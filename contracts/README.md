# Contratos

El OpenAPI canonico esta en `fadwa-platform/contracts/public-api.yaml` (dueña: platform).

`platform-public-api.json` es una **copia fijada y de solo lectura** de esa version (campo `x-pinned`).
No se edita a mano. Para actualizarla, regenerarla desde platform en un commit propio:

```
python -c "import yaml,json;d=yaml.safe_load(open('<platform>/contracts/public-api.yaml',encoding='utf-8'));d['x-pinned']={'source':'fadwa-platform contracts/public-api.yaml','platformCommit':'<sha>','version':d['info']['version']};json.dump(d,open('contracts/platform-public-api.json','w',encoding='utf-8'),ensure_ascii=False,indent=2,sort_keys=True)"
```

`tests/test_contract_matrix.py` valida los fixtures contra esta copia y falla si el contrato cambia algo que el borde usa
o si un esquema declara costo, stock, receta o datos de personas. Los fixtures son escritos a mano segun el contrato;
la prueba de que platform realmente responde asi esta en `fadwa-platform/servicio/public/tests/`.

Estado: 0.3.0-orders, servidor real en platform (PR #176). Pedidos apagados por defecto (`ORDERS_ENABLED`).
