-- Analytics layer: all business logic lives in SQL views, so any BI tool can reuse it.

DROP VIEW IF EXISTS v_ultima_cotizacion;
CREATE VIEW v_ultima_cotizacion AS
SELECT casa, fecha, compra, venta, spread_pct
FROM (
    SELECT c.*,
           ROW_NUMBER() OVER (PARTITION BY casa ORDER BY fecha DESC) AS rn
    FROM cotizaciones c
)
WHERE rn = 1;

DROP VIEW IF EXISTS v_retornos;
CREATE VIEW v_retornos AS
SELECT
    casa,
    fecha,
    venta,
    ROUND((venta / LAG(venta) OVER (PARTITION BY casa ORDER BY fecha) - 1) * 100, 4)
        AS retorno_diario_pct,
    ROUND(AVG(venta) OVER (
        PARTITION BY casa ORDER BY fecha ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ), 2) AS media_movil_7obs
FROM cotizaciones;

-- "Brecha": premium of each rate over the official one, same day.
DROP VIEW IF EXISTS v_brecha;
CREATE VIEW v_brecha AS
SELECT
    c.fecha,
    c.casa,
    c.venta,
    o.venta AS venta_oficial,
    ROUND((c.venta / o.venta - 1) * 100, 2) AS brecha_pct
FROM cotizaciones c
JOIN cotizaciones o ON o.fecha = c.fecha AND o.casa = 'oficial'
WHERE c.casa <> 'oficial';

DROP VIEW IF EXISTS v_mensual;
CREATE VIEW v_mensual AS
SELECT
    casa,
    SUBSTR(fecha, 1, 7) AS mes,
    ROUND(AVG(venta), 2) AS venta_promedio,
    MIN(venta) AS venta_min,
    MAX(venta) AS venta_max,
    COUNT(*) AS observaciones
FROM cotizaciones
GROUP BY casa, SUBSTR(fecha, 1, 7);
