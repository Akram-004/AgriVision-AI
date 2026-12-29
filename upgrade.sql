USE agrivision_auth;
CREATE TABLE IF NOT EXISTS account_access (
 user_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
 verified TINYINT(1) NOT NULL DEFAULT 0,
 account_role ENUM('farmer','admin') NOT NULL DEFAULT 'farmer',
 google_id VARCHAR(255) CHARACTER SET ascii COLLATE ascii_bin UNIQUE,
 FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;
INSERT IGNORE INTO account_access(user_id) SELECT id FROM users;
-- End sessions issued before email verification was required.
DELETE s FROM sessions s JOIN account_access a ON a.user_id=s.user_id WHERE a.verified=0;
