CREATE DATABASE IF NOT EXISTS campus_repair_nlp
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

USE campus_repair_nlp;

CREATE TABLE IF NOT EXISTS repair_reports (
  id INT NOT NULL AUTO_INCREMENT,
  event_code VARCHAR(40) NULL,
  raw_text TEXT NOT NULL,
  building VARCHAR(60) NULL,
  floor VARCHAR(20) NULL,
  area VARCHAR(60) NULL,
  device VARCHAR(60) NULL,
  issue VARCHAR(120) NULL,
  priority VARCHAR(16) NOT NULL DEFAULT 'normal',
  status VARCHAR(20) NOT NULL DEFAULT 'new',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_reports_event (event_code),
  KEY ix_reports_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS work_orders (
  id INT NOT NULL AUTO_INCREMENT,
  report_id INT NOT NULL,
  related_report_id INT NULL,
  title VARCHAR(160) NOT NULL,
  summary TEXT NOT NULL,
  priority VARCHAR(16) NOT NULL DEFAULT 'normal',
  status VARCHAR(20) NOT NULL DEFAULT 'draft',
  generation_provider VARCHAR(80) NOT NULL DEFAULT 'template',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_work_orders_status (status),
  CONSTRAINT fk_work_orders_report FOREIGN KEY (report_id) REFERENCES repair_reports (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

INSERT INTO repair_reports
  (id, event_code, raw_text, building, floor, area, device, issue, priority, status, created_at)
VALUES
  (1001, 'DEMO-WATER-01', '图书馆二楼东侧饮水机无法出水，按键后没有反应。', '图书馆', '2F', '东侧', '饮水机', '无法出水', 'normal', 'new', NOW()),
  (1002, 'DEMO-WATER-01', '图书馆2F东边饮水机不出水，指示灯亮着。', '图书馆', '2F', '东侧', '饮水机', '无法出水', 'normal', 'new', NOW()),
  (1003, 'DEMO-WATER-02', '图书馆二楼西侧饮水机水流很小。', '图书馆', '2F', '西侧', '饮水机', '无法出水', 'normal', 'new', NOW()),
  (1004, 'DEMO-WATER-01', '图书馆二楼东侧开水器按了没反应，不能出水。', '图书馆', '2F', '东侧', '开水器', '无法出水', 'normal', 'new', NOW()),
  (1005, 'DEMO-AC-01', '教学楼三楼西侧空调无法启动，遥控器有显示。', '教学楼', '3F', '西侧', '空调', '无法启动', 'normal', 'new', NOW()),
  (1006, 'DEMO-AC-01', '教学楼3F西边教室空调开不了。', '教学楼', '3F', '西侧', '空调', '无法启动', 'normal', 'new', NOW()),
  (1007, 'DEMO-AC-02', '实验楼四楼空调运行有异响。', '实验楼', '4F', NULL, '空调', '运行异响', 'normal', 'new', NOW()),
  (1008, 'DEMO-LEAK-01', '食堂一楼东侧水龙头漏水，地面有积水。', '食堂', '1F', '东侧', '水龙头', '漏水', 'high', 'new', NOW()),
  (1009, 'DEMO-LEAK-01', '食堂东门旁水龙头一直滴水，地面湿滑。', '食堂', '1F', '东侧', '水龙头', '漏水', 'high', 'new', NOW()),
  (1010, 'DEMO-LIGHT-01', '宿舍楼五楼走廊照明灯频闪。', '宿舍楼', '5F', '走廊', '照明灯', '照明异常', 'normal', 'new', NOW()),
  (1011, 'DEMO-ACCESS-01', '图书馆一楼东门门禁刷卡无反应。', '图书馆', '1F', '东门', '门禁', '无法连接', 'normal', 'new', NOW()),
  (1012, 'DEMO-PRINT-01', '行政楼二楼打印机卡纸，无法打印。', '行政楼', '2F', NULL, '打印机', '打印异常', 'normal', 'new', NOW())
ON DUPLICATE KEY UPDATE
  event_code = VALUES(event_code), raw_text = VALUES(raw_text), building = VALUES(building),
  floor = VALUES(floor), area = VALUES(area), device = VALUES(device), issue = VALUES(issue),
  priority = VALUES(priority), status = VALUES(status);

INSERT INTO work_orders
  (id, report_id, related_report_id, title, summary, priority, status, generation_provider, created_at)
VALUES
  (2001, 1001, 1002, '图书馆2F东侧饮水机无法出水', '演示数据：同一事件的历史报修已关联；请值班人员到场检查供水与按键状态。', 'normal', 'draft', 'template', NOW()),
  (2002, 1005, 1006, '教学楼3F西侧 空调无法启动', '演示数据：两条描述指向同一位置和设备；请核验遥控器与电源状态。', 'normal', 'draft', 'template', NOW())
ON DUPLICATE KEY UPDATE
  report_id = VALUES(report_id), related_report_id = VALUES(related_report_id),
  title = VALUES(title), summary = VALUES(summary), priority = VALUES(priority), status = VALUES(status),
  generation_provider = VALUES(generation_provider);
