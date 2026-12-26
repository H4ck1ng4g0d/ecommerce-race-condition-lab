# Race Conditions en e-commerce: por qué HTTP 200 no es un Oracle

**Una investigación de lógica de negocio con Hunter’s Loop 11.0, un laboratorio reproducible y una corrección atómica.**

> **Alcance y divulgación.** Este artículo utiliza una aplicación y datos completamente ficticios. El laboratorio se ejecuta en tu propio equipo, no realiza peticiones a comercios externos y no describe una vulnerabilidad confirmada de ninguna empresa. Los resultados expuestos se verificaron ejecutando el código incluido.

## El problema: dos peticiones válidas, un resultado inválido

Imagina un carrito en el que cada cliente puede tener **como máximo 100 unidades de un SKU**. El carrito contiene 90. Una petición para añadir 10 unidades es válida: `90 + 10 = 100`. Una segunda petición para añadir otras 10 debería rechazarse.

¿Qué sucede si ambas peticiones llegan casi simultáneamente? Una implementación puede comprobar el límite, permitir las dos operaciones y terminar persistiendo **110 unidades**. No hace falta alterar parámetros ni falsificar usuarios: el problema reside en la separación temporal entre comprobar una condición y modificar el estado.

Esa clase de defecto es una **Race Condition**, y la forma relevante para este escenario es **TOCTOU** (*Time of Check to Time of Use*).

## 1. De la operación de negocio a la frontera

Para que la prueba sea falsable, definimos el sistema antes de enviar nada:

| Elemento | Definición del laboratorio |
|---|---|
| Actor | Comprador `lab-account-a` |
| Recurso | Línea `cart_items.id = 1` |
| Operación | Incrementar en 10 unidades |
| Estado inicial | `quantity = 90` |
| Regla de negocio | Máximo 100 unidades por línea |
| Frontera crítica | **Estado y tiempo**; también ownership |
| Invariante | `0 ≤ quantity_persistida ≤ 100` |
| Oracle | Consulta independiente a SQLite tras finalizar ambas operaciones |

**Hipótesis:** si el servidor valida `quantity + delta ≤ 100` y posteriormente incrementa la cantidad sin una operación atómica, dos peticiones pueden aprobarse usando el mismo estado obsoleto y violar el límite.

## 2. Baseline antes de la concurrencia

Primero hay que conocer el comportamiento esperado de una única operación. Con 90 unidades, `+10` debe llegar a 100. Otra operación `+10` después de que la primera termine no debe persistir 110. Esto identifica la regla y distingue un fallo de límite general de un fallo provocado por concurrencia.

En este laboratorio, cada escenario empieza **de nuevo con 90**, evitando que un resultado anterior contamine la siguiente prueba.

## 3. La condición de carrera, paso a paso

```mermaid
sequenceDiagram
    participant A as Petición A (+10)
    participant B as Petición B (+10)
    participant DB as Base de datos
    A->>DB: Leer cantidad
    DB-->>A: 90
    B->>DB: Leer cantidad
    DB-->>B: 90
    Note over A,B: Ambas validan 90 + 10 ≤ 100
    A->>DB: Incrementar cantidad +10
    B->>DB: Incrementar cantidad +10
    Note over DB: Estado final = 110
```

La lectura y la validación pueden ser individualmente correctas. El defecto es que la validación ya no describe el estado **en el momento del incremento**. En el laboratorio usamos una barrera de sincronización después de ambas lecturas para reproducir ese interleaving de forma determinista; eso es instrumentación local, no una técnica de evasión sobre un objetivo real.

Una implementación vulnerable simplificada sería:

```python
current = db.read_quantity(cart_item_id)
if current + delta <= 100:
    db.increment_quantity(cart_item_id, delta)  # La validación no es atómica
    return 200
return 409
```

El detalle importante es que se usa un **incremento** posterior. Si ambos hilos simplemente escribieran `100`, podríamos observar una actualización perdida, pero no necesariamente una cantidad superior al límite. Son defectos relacionados, pero no idénticos.

## 4. Laboratorio reproducible con Python y SQLite

El repositorio adjunto incluye [`lab/race_lab.py`](lab/race_lab.py). Requiere únicamente Python 3 y su biblioteca estándar; no instala dependencias ni abre conexiones de red.

```bash
python3 lab/race_lab.py
```

**Salida observada en la ejecución de verificación:**

```text
mode=vulnerable; baseline=90; limit=100; requests=+10,+10
request_1: 200 accepted (validated stale quantity=90)
request_2: 200 accepted (validated stale quantity=90)
independent_oracle=110; invariant=VIOLATED
---
mode=safe; baseline=90; limit=100; requests=+10,+10
request_1: 200 accepted
request_2: 409 denied
independent_oracle=100; invariant=RESPECTED
```

Los códigos `200` y `409` son **resultados simulados por las funciones locales**, no respuestas de un servicio HTTP externo. Lo que acredita la vulnerabilidad del ejemplo es la consulta posterior a la base de datos.

## 5. El Oracle es ley

**HTTP 200 no significa que se haya roto la regla.** Una API puede aceptar una petición de forma asíncrona, devolver datos calculados antes de consolidar una transacción, reintentar operaciones o aplicar controles durante la persistencia. El código de estado, por sí solo, no responde a la pregunta de seguridad.

| Estado final persistido | Interpretación |
|---|---|
| `110` | **CONFIRMED en el laboratorio vulnerable:** el límite fue vulnerado. |
| `100` | **PASSED en la ejecución segura:** no se superó el límite; una petición fue rechazada. |
| `90` | No se persistió ningún incremento; revisar rechazo, rollback o montaje de la prueba. |
| No verificable | **INCONCLUSIVE:** falta el Oracle independiente. |

Un único resultado PASSED no demuestra que todos los posibles interleavings sean seguros. La conclusión debe limitarse a las condiciones y evidencias observadas.

## 6. Remediación: mover la regla al mismo acto de escritura

Una corrección adecuada en este laboratorio combina **autorización y límite** dentro de una actualización condicional atómica:

```sql
UPDATE cart_items
SET quantity = quantity + :delta
WHERE id = :item_id
  AND owner_id = :authenticated_user
  AND quantity + :delta BETWEEN 0 AND 100;
```

Después, se verifica que `rowcount == 1`. Si ninguna fila cambió, no se acepta la operación. En SQLite, esta sentencia individual se ejecuta atómicamente; el motor coordina las escrituras concurrentes, y la segunda operación evalúa la condición contra el estado actualizado.

Una implementación de producción también debe considerar **stock compartido, reservas, carritos distribuidos, expiraciones, idempotencia, retries y aislamiento transaccional**. El límite por línea no equivale automáticamente al control de stock global. Una restricción `CHECK (quantity <= 100)` puede añadir defensa en profundidad, pero no sustituye los controles de ownership ni garantiza por sí sola el resto de invariantes.

## 7. Hunter’s Loop 11.0 aplicado

1. **Operación / familia:** incremento de cantidad / Race Condition.
2. **Flujo:** comprador → carrito → actualización de cantidad.
3. **Frontera:** estado persistido, tiempo y autorización de propiedad.
4. **Petición y Oracle:** `+10`, lectura independiente de la BD.
5. **Hipótesis:** la comprobación y el incremento no son atómicos.
6. **Baseline:** 90 → 100 con una sola operación.
7. **Prueba mínima:** dos incrementos concurrentes, misma cantidad inicial.
8. **Interpretación:** no contar `200`; leer el estado final.
9. **Decisión:** CONFIRMED para el código vulnerable, PASSED para el seguro, **solo dentro de este laboratorio**.

## 8. Qué me llevo como investigador y como AppSec Engineer

El valor de una prueba de concurrencia está en **definir previamente el invariante**, controlar el estado inicial, reproducir la condición y observar un resultado independiente. La parte ofensiva identifica una frontera temporal; la parte de ingeniería corrige esa frontera con un contrato atómico en la capa que controla la persistencia.

**Conclusión:** no busques respuestas `200`; busca estados que nunca deberían existir. Ese cambio de perspectiva convierte una ráfaga de peticiones en una investigación reproducible y defendible.

---

**Etiquetas:** `Application Security` · `Race Conditions` · `TOCTOU` · `Business Logic` · `Python` · `SQLite` · `E-commerce`

**Nota editorial:** artículo educativo original; no identifica ni divulga un hallazgo real de Bug Bounty.
