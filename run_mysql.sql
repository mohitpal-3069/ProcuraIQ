-- MySQL 8.0+ | Run from the repository root in the mysql CLI.
SET NAMES utf8mb4;
CREATE DATABASE procuraiq CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs;
USE procuraiq;
CREATE TABLE jnpa_nov2025(report_row INT PRIMARY KEY,order_id VARCHAR(150) UNIQUE,order_date DATE,supplier VARCHAR(200),value_inr DECIMAL(18,2));
CREATE TABLE demo_orders(order_id VARCHAR(40) PRIMARY KEY,order_date DATE,supplier VARCHAR(200),item TEXT,quantity DECIMAL(12,2),unit_price DECIMAL(14,2),status VARCHAR(50),expected_delivery DATE,actual_delivery DATE);
LOAD DATA LOCAL INFILE 'data/jnpa_nov2025.csv' INTO TABLE jnpa_nov2025
CHARACTER SET utf8mb4 FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' ESCAPED BY '"'
LINES TERMINATED BY '\n' IGNORE 1 LINES
;
LOAD DATA LOCAL INFILE 'data/procurement_orders.csv' INTO TABLE demo_orders
CHARACTER SET utf8mb4 FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' ESCAPED BY '"'
LINES TERMINATED BY '\n' IGNORE 1 LINES
(order_id,order_date,supplier,item,quantity,unit_price,status,@due,@done) SET expected_delivery=NULLIF(@due,''),actual_delivery=NULLIF(@done,'');
SOURCE sql/procurement.sql
