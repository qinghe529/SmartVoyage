CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(32) PRIMARY KEY,
    display_name VARCHAR(80) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS events (
    id VARCHAR(32) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    category VARCHAR(32) NOT NULL,
    artist_team VARCHAR(120) NOT NULL,
    city VARCHAR(50) NOT NULL,
    venue VARCHAR(120) NOT NULL,
    description TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'ON_SALE',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_events_city_status (city, status),
    INDEX idx_events_category_status (category, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS performances (
    id VARCHAR(32) PRIMARY KEY,
    event_id VARCHAR(32) NOT NULL,
    start_time DATETIME NOT NULL,
    end_time DATETIME NOT NULL,
    venue VARCHAR(120) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'SCHEDULED',
    CONSTRAINT fk_performance_event
        FOREIGN KEY (event_id) REFERENCES events(id),
    INDEX idx_performances_event_time (event_id, start_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS ticket_types (
    id VARCHAR(32) PRIMARY KEY,
    performance_id VARCHAR(32) NOT NULL,
    name VARCHAR(50) NOT NULL,
    price DECIMAL(10, 2) NOT NULL,
    total_stock INT NOT NULL,
    remaining_stock INT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    CONSTRAINT fk_ticket_type_performance
        FOREIGN KEY (performance_id) REFERENCES performances(id),
    INDEX idx_ticket_types_performance (performance_id, name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS orders (
    id VARCHAR(32) PRIMARY KEY,
    buyer_id VARCHAR(32) NOT NULL,
    performance_id VARCHAR(32) NOT NULL,
    ticket_type_id VARCHAR(32) NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    total_amount DECIMAL(10, 2) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'CREATED',
    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
    request_id VARCHAR(64) NOT NULL,
    draft_id VARCHAR(64) NOT NULL,
    draft_version INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    cancelled_at DATETIME NULL,
    CONSTRAINT fk_order_user FOREIGN KEY (buyer_id) REFERENCES users(id),
    CONSTRAINT fk_order_performance FOREIGN KEY (performance_id) REFERENCES performances(id),
    CONSTRAINT fk_order_ticket_type FOREIGN KEY (ticket_type_id) REFERENCES ticket_types(id),
    INDEX idx_orders_buyer_time (buyer_id, created_at),
    INDEX idx_orders_performance_status (performance_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS weather_data (
    id INT AUTO_INCREMENT PRIMARY KEY,
    city VARCHAR(50) NOT NULL,
    fx_date DATE NOT NULL,
    sunrise TIME NULL,
    sunset TIME NULL,
    moonrise TIME NULL,
    moonset TIME NULL,
    moon_phase VARCHAR(20) NULL,
    moon_phase_icon VARCHAR(10) NULL,
    temp_max INT NULL,
    temp_min INT NULL,
    icon_day VARCHAR(10) NULL,
    text_day VARCHAR(20) NULL,
    icon_night VARCHAR(10) NULL,
    text_night VARCHAR(20) NULL,
    wind360_day INT NULL,
    wind_dir_day VARCHAR(20) NULL,
    wind_scale_day VARCHAR(10) NULL,
    wind_speed_day INT NULL,
    wind360_night INT NULL,
    wind_dir_night VARCHAR(20) NULL,
    wind_scale_night VARCHAR(10) NULL,
    wind_speed_night INT NULL,
    precip DECIMAL(5, 1) NULL,
    uv_index INT NULL,
    humidity INT NULL,
    pressure INT NULL,
    vis INT NULL,
    cloud INT NULL,
    update_time DATETIME NULL,
    UNIQUE KEY unique_city_date (city, fx_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
