CREATE TABLE IF NOT EXISTS users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(80) NOT NULL,
  email VARCHAR(120) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('customer', 'admin') NOT NULL DEFAULT 'customer',
  created TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS hotels (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  area VARCHAR(80) NOT NULL,
  cuisine VARCHAR(60) NOT NULL DEFAULT 'South Indian',
  description VARCHAR(255) NOT NULL DEFAULT '',
  delivery_mins INT NOT NULL DEFAULT 30,
  delivery_fee DECIMAL(6,2) NOT NULL DEFAULT 25.00,
  is_open TINYINT(1) NOT NULL DEFAULT 1,
  lat DOUBLE NOT NULL,
  lng DOUBLE NOT NULL,
  INDEX idx_hotels_coords (lat, lng),
  INDEX idx_hotels_cuisine (cuisine)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS menu (
  id INT AUTO_INCREMENT PRIMARY KEY,
  hotel_id INT NOT NULL,
  category VARCHAR(60) NOT NULL DEFAULT 'Main',
  item VARCHAR(100) NOT NULL,
  description VARCHAR(200) NOT NULL DEFAULT '',
  price DECIMAL(8,2) NOT NULL,
  is_veg TINYINT(1) NOT NULL DEFAULT 1,
  is_available TINYINT(1) NOT NULL DEFAULT 1,
  FOREIGN KEY (hotel_id) REFERENCES hotels(id) ON DELETE CASCADE,
  INDEX idx_menu_hotel (hotel_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS orders (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  hotel_id INT NOT NULL,
  subtotal DECIMAL(10,2) NOT NULL,
  delivery_fee DECIMAL(6,2) NOT NULL DEFAULT 0.00,
  total DECIMAL(10,2) NOT NULL,
  address VARCHAR(255) NOT NULL,
  notes VARCHAR(255) NOT NULL DEFAULT '',
  payment VARCHAR(20) NOT NULL,
  status ENUM('Placed', 'Preparing', 'Out for delivery', 'Delivered', 'Cancelled') NOT NULL DEFAULT 'Placed',
  created TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (hotel_id) REFERENCES hotels(id) ON DELETE CASCADE,
  INDEX idx_orders_user (user_id, created)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS order_items (
  id INT AUTO_INCREMENT PRIMARY KEY,
  order_id INT NOT NULL,
  menu_id INT NULL,
  item_name VARCHAR(100) NOT NULL,
  qty INT NOT NULL,
  price DECIMAL(8,2) NOT NULL,
  FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
  FOREIGN KEY (menu_id) REFERENCES menu(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ratings (
  user_id INT NOT NULL,
  hotel_id INT NOT NULL,
  stars TINYINT NOT NULL,
  review VARCHAR(255) NOT NULL DEFAULT '',
  created TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id, hotel_id),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (hotel_id) REFERENCES hotels(id) ON DELETE CASCADE
) ENGINE=InnoDB;

INSERT INTO hotels (name, area, cuisine, description, delivery_mins, delivery_fee, is_open, lat, lng) VALUES
  ('Marina Meals', 'Triplicane', 'Coastal', 'Homestyle coastal meals, crispy fish fry, and spicy curries.', 25, 25.00, 1, 13.0569, 80.2785),
  ('Dosa Junction', 'T. Nagar', 'South Indian', 'Golden ghee roasts, soft idlis, and strong degree filter coffee.', 20, 20.00, 1, 13.0418, 80.2341),
  ('Biryani Point', 'Anna Nagar', 'Biryani', 'Slow-cooked wood-fired dum biryani served with salna and raita.', 35, 30.00, 1, 13.0850, 80.2101),
  ('Velachery Tiffins', 'Velachery', 'South Indian', 'All-day tiffin classics, hot pongal, and freshly ground chutneys.', 25, 20.00, 1, 12.9815, 80.2180),
  ('Chettinad Spice House', 'Nungambakkam', 'Chettinad', 'Bold Karaikudi flavors, pepper chicken, and flaky parottas.', 30, 30.00, 1, 13.0569, 80.2425),
  ('Besant Bakehouse', 'Besant Nagar', 'Bakery & Cafe', 'Artisan puffs, cold brew coffee, and warm chocolate brownies.', 20, 15.00, 1, 13.0002, 80.2668);

INSERT INTO menu (hotel_id, category, item, description, price, is_veg) VALUES
  (1, 'Meals', 'Veg meals', 'Rice, sambar, rasam, kootu, poriyal, appalam & curd', 120.00, 1),
  (1, 'Starters', 'Fish fry', 'Seer fish marinated in red chilli and roasted crisp', 180.00, 0),
  (1, 'Meals', 'Prawn thokku rice', 'Spiced coastal prawn masala tossed with steamed rice', 210.00, 0),
  (1, 'Drinks', 'Buttermilk (Neer mor)', 'Chilled spiced buttermilk with curry leaves & ginger', 35.00, 1),

  (2, 'Dosa', 'Masala dosa', 'Crisp fermented crepe stuffed with spiced potato masala', 80.00, 1),
  (2, 'Dosa', 'Ghee podi dosa', 'Roasted in pure ghee with house-made idli podi', 110.00, 1),
  (2, 'Tiffin', 'Medu vada (2 pcs)', 'Crispy lentil doughnuts with sambar and coconut chutney', 55.00, 1),
  (2, 'Drinks', 'Filter coffee', 'Traditional brass-tumbler degree filter coffee', 30.00, 1),

  (3, 'Biryani', 'Chicken biryani', 'Fragrant seeraga samba dum biryani with egg & raita', 220.00, 0),
  (3, 'Biryani', 'Veg biryani', 'Spiced garden vegetables layered with saffron rice', 160.00, 1),
  (3, 'Biryani', 'Mutton biryani', 'Tender slow-braised mutton cooked over charcoal dum', 290.00, 0),
  (3, 'Sides', 'Chicken 65', 'Crispy tempered red-chilli boneless chicken bites', 175.00, 0),

  (4, 'Tiffin', 'Idli (4 pieces)', 'Fluffy steamed rice cakes with three chutneys & sambar', 50.00, 1),
  (4, 'Tiffin', 'Ven pongal', 'Ghee-rich rice & moong dal finished with cashews & pepper', 70.00, 1),
  (4, 'Dosa', 'Onion rava dosa', 'Lacy semolina crepe topped with crisp onions & green chillies', 95.00, 1),
  (4, 'Sweets', 'Rava kesari', 'Warm saffron semolina sweet with roasted cashews', 55.00, 1),

  (5, 'Mains', 'Chettinad pepper chicken', 'Fiery black pepper and fennel chicken roast', 235.00, 0),
  (5, 'Breads', 'Madurai bun parotta (2 pcs)', 'Layered flaky parottas served with rich veg/non-veg salna', 90.00, 1),
  (5, 'Mains', 'Paneer milagu varuval', 'Cottage cheese tossed in freshly pounded Chettinad spices', 195.00, 1),
  (5, 'Drinks', 'Rose milk', 'Chilled sweet milk infused with damask rose syrup', 45.00, 1),

  (6, 'Savory', 'Veg puff (2 pcs)', 'Golden flaky pastry filled with spiced masala veggies', 65.00, 1),
  (6, 'Savory', 'Chicken roll', 'Warm toasted wrap with smoky pepper chicken & mint mayo', 120.00, 0),
  (6, 'Desserts', 'Fudge brownie', 'Rich dark chocolate square baked with sea salt', 95.00, 1),
  (6, 'Drinks', 'Iced cold brew', 'Smooth 16-hour steeped Chikmagalur cold brew coffee', 110.00, 1);
