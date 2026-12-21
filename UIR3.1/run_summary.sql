SELECT COUNT(*) AS "Поступило",
       SUM(lost) AS "Потеряно",
       COUNT(finish_ms) AS "Обслужено",
       COUNT(*) - SUM(lost) - COUNT(finish_ms) AS "Осталось",
       ROUND(1.0E2 * SUM(lost) / COUNT(*), 3) AS "Потери, %",
       ROUND(5.0E1 * SUM(COALESCE(finish_ms, horizon_ms) - start_ms) / NULLIF(horizon_ms, 0), 3) AS "Загрузка, %",
       ROUND(AVG(CAST(start_ms - arrival_ms AS DOUBLE)) / 1000, 3) AS "Ожидание, с",
       ROUND(STDDEV_SAMP(start_ms - arrival_ms) / 1000, 3) AS "СКО ожидания, с",
       ROUND(AVG(CAST(finish_ms - arrival_ms AS DOUBLE)) / 1000, 3) AS "Пребывание, с",
       ROUND(STDDEV_SAMP(finish_ms - arrival_ms) / 1000, 3) AS "СКО пребывания, с",
       ROUND(1.0E3 * COUNT(finish_ms) / NULLIF(horizon_ms, 0), 6) AS "Производительность, заявок/с"
FROM (
    SELECT e.agent_id,
           MIN(CASE WHEN b.name = 'root.source' THEN DATEDIFF('ms', root.date, e.entry_date) END) AS arrival_ms,
           MIN(CASE WHEN b.name IN ('root.П1', 'root.П2') THEN DATEDIFF('ms', root.date, e.entry_date) END) AS start_ms,
           MAX(CASE WHEN b.name IN ('root.sink1', 'root.sink2') THEN DATEDIFF('ms', root.date, e.entry_date) END) AS finish_ms,
           MAX(CASE WHEN b.name = 'root.sink' THEN 1 ELSE 0 END) AS lost
    FROM flowchart_entries_raw_log e
    JOIN agents_raw_log b ON b.id = e.block_id
    JOIN agents_raw_log root ON root.id = 0
    WHERE b.name IN ('root.source', 'root.П1', 'root.П2', 'root.sink', 'root.sink1', 'root.sink2')
    GROUP BY e.agent_id
) jobs
CROSS JOIN (
    SELECT DATEDIFF('ms', MIN(root.date), MAX(e.entry_date)) AS horizon_ms
    FROM flowchart_entries_raw_log e
    JOIN agents_raw_log root ON root.id = 0
) observation
GROUP BY horizon_ms
