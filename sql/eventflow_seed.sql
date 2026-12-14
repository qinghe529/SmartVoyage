INSERT INTO users (id, display_name) VALUES
('USER-001', '演示用户 A'),
('USER-002', '演示用户 B')
ON DUPLICATE KEY UPDATE display_name = VALUES(display_name);

INSERT INTO events (
    id, name, category, artist_team, city, venue, description, status
) VALUES
(
    'EVT-001', '周杰伦嘉年华巡演', 'concert', '周杰伦',
    '上海', '上海体育场', '周杰伦嘉年华世界巡回演唱会上海站', 'ON_SALE'
),
(
    'EVT-002', '五月天回到那一天', 'concert', '五月天',
    '北京', '国家体育场', '五月天巡回演唱会北京站', 'ON_SALE'
),
(
    'EVT-003', '城市音乐节', 'festival', '多组艺人',
    '广州', '海心沙亚运公园', '城市户外音乐节', 'ON_SALE'
),
(
    'EVT-004', '上海城市篮球赛', 'sports', '上海队 vs 北京队',
    '上海', '东方体育中心', '城市篮球邀请赛', 'ON_SALE'
)
ON DUPLICATE KEY UPDATE
    name = VALUES(name), category = VALUES(category),
    artist_team = VALUES(artist_team), city = VALUES(city),
    venue = VALUES(venue), description = VALUES(description),
    status = VALUES(status);

INSERT INTO performances (
    id, event_id, start_time, end_time, venue, status
) VALUES
('PERF-001', 'EVT-001', '2026-11-20 19:30:00', '2026-11-20 22:00:00', '上海体育场', 'SCHEDULED'),
('PERF-002', 'EVT-001', '2026-11-21 19:30:00', '2026-11-21 22:00:00', '上海体育场', 'SCHEDULED'),
('PERF-003', 'EVT-002', '2026-12-05 19:00:00', '2026-12-05 22:00:00', '国家体育场', 'SCHEDULED'),
('PERF-004', 'EVT-003', '2026-12-12 14:00:00', '2026-12-12 22:00:00', '海心沙亚运公园', 'SCHEDULED'),
('PERF-005', 'EVT-004', '2026-12-18 19:30:00', '2026-12-18 21:30:00', '东方体育中心', 'SCHEDULED')
ON DUPLICATE KEY UPDATE
    event_id = VALUES(event_id), start_time = VALUES(start_time),
    end_time = VALUES(end_time), venue = VALUES(venue), status = VALUES(status);

INSERT INTO ticket_types (
    id, performance_id, name, price, total_stock, remaining_stock, status
) VALUES
('TT-001', 'PERF-001', '看台', 680.00, 800, 120, 'ACTIVE'),
('TT-002', 'PERF-001', '内场', 1280.00, 300, 8, 'ACTIVE'),
('TT-003', 'PERF-002', '看台', 680.00, 800, 360, 'ACTIVE'),
('TT-004', 'PERF-002', 'VIP', 1880.00, 100, 12, 'ACTIVE'),
('TT-005', 'PERF-003', '看台', 580.00, 1000, 420, 'ACTIVE'),
('TT-006', 'PERF-004', '单日票', 399.00, 1500, 900, 'ACTIVE'),
('TT-007', 'PERF-005', '普通票', 280.00, 600, 90, 'ACTIVE')
ON DUPLICATE KEY UPDATE
    performance_id = VALUES(performance_id), name = VALUES(name),
    price = VALUES(price), total_stock = VALUES(total_stock),
    status = VALUES(status);

INSERT INTO weather_data (
    city, fx_date, text_day, text_night, temp_min, temp_max,
    precip, humidity, wind_dir_day, wind_scale_day, update_time
) VALUES
('上海', '2026-11-20', '多云', '小雨', 14, 21, 20.0, 72, '东南风', '1-3', '2026-11-08 09:00:00'),
('上海', '2026-11-21', '晴', '多云', 13, 22, 0.0, 58, '东北风', '1-3', '2026-11-08 09:00:00'),
('北京', '2026-12-05', '晴', '晴', -2, 8, 0.0, 36, '西北风', '3-4', '2026-11-08 09:00:00'),
('广州', '2026-12-12', '多云', '多云', 18, 26, 10.0, 68, '东风', '1-3', '2026-11-08 09:00:00')
ON DUPLICATE KEY UPDATE
    text_day = VALUES(text_day), text_night = VALUES(text_night),
    temp_min = VALUES(temp_min), temp_max = VALUES(temp_max),
    precip = VALUES(precip), humidity = VALUES(humidity),
    wind_dir_day = VALUES(wind_dir_day), wind_scale_day = VALUES(wind_scale_day),
    update_time = VALUES(update_time);
