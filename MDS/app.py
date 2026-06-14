from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_mysqldb import MySQL
import MySQLdb.cursors
from datetime import datetime

app = Flask(__name__)
app.secret_key = "dairyfarmsecret"

# ---------------- DATABASE CONFIG ----------------
app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = '2975'
app.config['MYSQL_DB'] = 'DFMS'

mysql = MySQL(app)


# ======================================================
# 🏠 HOME
# ======================================================
@app.route('/')
def home():
    return render_template('home.html')


# ======================================================
# 👤 CUSTOMER REGISTRATION (NO HASHING)
# ======================================================
@app.route('/register_customer', methods=['GET', 'POST'])
def register_customer():
    if request.method == 'POST':
        name = request.form['name']
        phone = request.form['phone']
        password = request.form['password']
        confirm = request.form['confirm_password']

        if password != confirm:
            flash("Passwords do not match!", "error")
            return redirect(url_for('register_customer'))

        cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

        cursor.execute("SELECT * FROM customers WHERE phone_number=%s", (phone,))
        existing = cursor.fetchone()

        if existing:
            flash("Phone number already registered!", "error")
            return redirect(url_for('register_customer'))

        cursor.execute("""
            INSERT INTO customers (name, phone_number, password)
            VALUES (%s, %s, %s)
        """, (name, phone, password))

        mysql.connection.commit()
        cursor.close()

        flash("Registration successful!")
        return redirect(url_for('login_customer'))

    return render_template('register_customer.html')


# ======================================================
# 👤 CUSTOMER LOGIN (NO HASHING)
# ======================================================
@app.route('/login_customer', methods=['GET', 'POST'])
def login_customer():
    if request.method == 'POST':
        phone = request.form['phone']
        password = request.form['password']

        cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cursor.execute(
            "SELECT * FROM customers WHERE phone_number=%s AND password=%s",
            (phone, password)
        )
        user = cursor.fetchone()
        cursor.close()

        if user:
            session['customer_id'] = user['customer_id']
            session['name'] = user['name']
            return redirect(url_for('view_products'))

        flash("Invalid credentials.")
        return redirect(url_for('login_customer'))

    return render_template('login_customer.html')


# ======================================================
# 👨‍💼 ADMIN LOGIN (PLAIN TEXT)
# ======================================================
@app.route('/login_admin', methods=['GET', 'POST'])
def login_admin():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
        cursor.execute(
            "SELECT * FROM admin WHERE email=%s AND password=%s",
            (email, password)
        )
        admin = cursor.fetchone()
        cursor.close()

        if admin:
            session['admin_id'] = admin['admin_id']
            flash("Admin login successful!", "success")
            return redirect(url_for('admin_dashboard'))
        else:
            flash("Invalid admin email or password.", "error")
            return redirect(url_for('login_admin'))

    return render_template('login_admin.html')



# ======================================================
# 📊 ADMIN DASHBOARD
# ======================================================
@app.route('/admin_dashboard')
def admin_dashboard():
    if 'admin_id' not in session:
        return redirect(url_for('login_admin'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    cursor.execute("SELECT COUNT(*) AS c FROM customers")
    total_customers = cursor.fetchone()['c']

    cursor.execute("SELECT COUNT(*) AS c FROM orders")
    total_orders = cursor.fetchone()['c']

    cursor.execute("SELECT COUNT(*) AS c FROM orders WHERE status='Pending'")
    pending_orders = cursor.fetchone()['c']

    cursor.execute("SELECT SUM(total_amount) AS total FROM orders WHERE status='Delivered'")
    total_revenue = cursor.fetchone()['total'] or 0

    cursor.close()

    return render_template(
        'admin_dashboard.html',
        total_customers=total_customers,
        total_orders=total_orders,
        pending_orders=pending_orders,
        total_revenue=total_revenue
    )


# ======================================================
# 📦 ADMIN VIEW ALL ORDERS
# ======================================================
@app.route('/view_all_orders')
def view_all_orders():
    if 'admin_id' not in session:
        return redirect(url_for('login_admin'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    # Get all orders + customer info
    cursor.execute("""
        SELECT o.*, 
               c.name AS customer_name, 
               c.phone_number AS customer_phone
        FROM orders o
        JOIN customers c ON o.customer_id = c.customer_id
        ORDER BY o.order_id DESC
    """)
    orders = cursor.fetchall()

    # Fetch items for each order (WITH IMAGE FIX)
    for o in orders:
        cursor.execute("""
            SELECT p.product_name, 
                   p.image,
                   oi.quantity, 
                   oi.unit, 
                   oi.amount
            FROM order_items oi
            JOIN products p ON oi.product_id = p.product_id
            WHERE oi.order_id=%s
        """, (o['order_id'],))

        o['items'] = cursor.fetchall()

    cursor.close()

    return render_template("admin_orders.html", orders=orders)



# ======================================================
# 📦 ADMIN PENDING ORDERS
# ======================================================
@app.route('/pending_orders')
def pending_orders():
    if 'admin_id' not in session:
        return redirect(url_for('login_admin'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("""
        SELECT o.*, c.name AS customer_name, c.phone_number
        FROM orders o
        JOIN customers c ON o.customer_id = c.customer_id
        WHERE o.status='Pending'
        ORDER BY o.order_id DESC
    """)
    orders = cursor.fetchall()

    for o in orders:
        cursor.execute("""
            SELECT p.product_name, p.image, oi.quantity, oi.unit, oi.amount
            FROM order_items oi
            JOIN products p ON oi.product_id = p.product_id
            WHERE oi.order_id=%s
        """, (o['order_id'],))
        o['items'] = cursor.fetchall()

    cursor.close()

    return render_template("pending_orders.html", orders=orders)


# ======================================================
# 🥛 PRODUCTS PAGE
# ======================================================
@app.route('/products')
def view_products():
    if 'customer_id' not in session:
        return redirect(url_for('login_customer'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("SELECT * FROM products WHERE is_deleted=0 ORDER BY product_id DESC")
    products = cursor.fetchall()
    cursor.close()

    return render_template("products.html", products=products)


# ======================================================
# 🛒 WISHLIST
# ======================================================
@app.route('/wishlist')
def wishlist():
    if 'customer_id' not in session:
        return redirect(url_for('login_customer'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("""
        SELECT w.*, p.product_name, p.image, p.unit, p.cost_per_unit,
               (w.quantity*p.cost_per_unit) AS total_amount
        FROM wishlist w
        JOIN products p ON w.product_id=p.product_id
        WHERE w.customer_id=%s
    """, (session['customer_id'],))
    items = cursor.fetchall()
    cursor.close()

    grand_total = sum(float(i['total_amount']) for i in items)

    return render_template("wishlist.html", wishlist=items, grand_total=grand_total)


@app.route('/add_to_wishlist/<int:product_id>', methods=['POST'])
def add_to_wishlist(product_id):
    qty = float(request.form.get('quantity', 1))
    cid = session['customer_id']

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("SELECT * FROM wishlist WHERE customer_id=%s AND product_id=%s",
                   (cid, product_id))
    existing = cursor.fetchone()

    if existing:
        cursor.execute("""
            UPDATE wishlist SET quantity=quantity+%s 
            WHERE wishlist_id=%s
        """, (qty, existing['wishlist_id']))
    else:
        cursor.execute("""
            INSERT INTO wishlist (customer_id, product_id, quantity)
            VALUES (%s,%s,%s)
        """, (cid, product_id, qty))

    mysql.connection.commit()
    cursor.close()

    flash("Added to cart.")
    return redirect(url_for('view_products'))


@app.route('/remove_from_wishlist/<int:wishlist_id>', methods=['POST'])
def remove_from_wishlist(wishlist_id):
    if 'customer_id' not in session:
        return redirect(url_for('login_customer'))

    cursor = mysql.connection.cursor()
    cursor.execute("DELETE FROM wishlist WHERE wishlist_id=%s AND customer_id=%s",
                   (wishlist_id, session['customer_id']))
    mysql.connection.commit()
    cursor.close()

    return redirect(url_for('wishlist'))



# ======================================================
# 🛒 PLACE ORDER FROM WISHLIST
# ======================================================
@app.route('/place_order_from_wishlist', methods=['POST'])
def place_order_from_wishlist():

    if 'customer_id' not in session:
        return redirect(url_for('login_customer'))

    cid = session['customer_id']
    address = request.form['address']

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("""
        SELECT w.*, p.product_name, p.cost_per_unit, p.unit, p.stock_quantity
        FROM wishlist w
        JOIN products p ON w.product_id = p.product_id
        WHERE w.customer_id=%s
    """, (cid,))
    items = cursor.fetchall()

    if not items:
        flash("Cart is empty.")
        return redirect(url_for('wishlist'))

    total_amount = 0
    for it in items:
        if it['quantity'] > it['stock_quantity']:
            flash(f"Not enough stock for {it['product_name']}")
            return redirect(url_for('wishlist'))

        total_amount += it['quantity'] * it['cost_per_unit']

    cursor.execute("""
        INSERT INTO orders (customer_id, address, total_amount, status)
        VALUES (%s,%s,%s,'Pending')
    """, (cid, address, total_amount))
    order_id = cursor.lastrowid

    for it in items:
        new_stock = it['stock_quantity'] - it['quantity']

        cursor.execute("""
            INSERT INTO order_items (order_id, product_id, quantity, unit, amount)
            VALUES (%s,%s,%s,%s,%s)
        """, (order_id, it['product_id'], it['quantity'], it['unit'],
              it['quantity'] * it['cost_per_unit']))

        cursor.execute("""
            UPDATE products SET stock_quantity=%s WHERE product_id=%s
        """, (new_stock, it['product_id']))

    cursor.execute("DELETE FROM wishlist WHERE customer_id=%s", (cid,))
    mysql.connection.commit()
    cursor.close()

    flash("Order placed!")
    return redirect(url_for('my_orders'))


# ======================================================
# 🧾 CUSTOMER MY ORDERS
# ======================================================
@app.route('/my_orders')
def my_orders():

    if 'customer_id' not in session:
        return redirect(url_for('login_customer'))

    cid = session['customer_id']

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("""
        SELECT o.*, c.name AS customer_name, c.phone_number,
            (SELECT COUNT(*) FROM feedback
             WHERE order_id=o.order_id AND customer_id=%s) AS feedback_given
        FROM orders o
        JOIN customers c ON o.customer_id=c.customer_id
        WHERE o.customer_id=%s
        ORDER BY o.order_id DESC
    """, (cid, cid))

    orders = cursor.fetchall()

    for o in orders:
        cursor.execute("""
            SELECT p.product_name, oi.quantity, oi.unit, oi.amount, p.image
            FROM order_items oi 
            JOIN products p ON oi.product_id=p.product_id
            WHERE oi.order_id=%s
        """, (o['order_id'],))

        o['items'] = cursor.fetchall()

    cursor.close()

    return render_template('my_orders.html', orders=orders)


# ======================================================
# ⭐ GIVE FEEDBACK
# ======================================================
@app.route('/give_feedback/<int:order_id>')
def give_feedback(order_id):

    if 'customer_id' not in session:
        return redirect(url_for('login_customer'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("SELECT * FROM orders WHERE order_id=%s", (order_id,))
    order = cursor.fetchone()
    cursor.close()

    if not order:
        flash("Order not found.")
        return redirect(url_for('my_orders'))

    return render_template('give_feedback.html', order=order)


@app.route('/submit_feedback/<int:order_id>', methods=['POST'])
def submit_feedback(order_id):

    if 'customer_id' not in session:
        return redirect(url_for('login_customer'))

    cid = session['customer_id']
    rating = request.form['rating']
    comment = request.form['comment']

    cursor = mysql.connection.cursor()
    cursor.execute("""
        INSERT INTO feedback (customer_id, order_id, rating, comment)
        VALUES (%s,%s,%s,%s)
    """, (cid, order_id, rating, comment))

    mysql.connection.commit()
    cursor.close()

    flash("Feedback submitted.")
    return redirect(url_for('my_orders'))

# ======================================================
# ✔ MARK ORDER AS DELIVERED  (Fix for BuildError)
# ======================================================
@app.route('/mark_order_delivered/<int:order_id>', methods=['POST'])
def mark_order_delivered(order_id):
    if 'customer_id' not in session:
        return redirect(url_for('login_customer'))

    cursor = mysql.connection.cursor()
    cursor.execute("""
        UPDATE orders 
        SET status='Delivered', delivered_time=NOW()
        WHERE order_id=%s
    """, (order_id,))
    mysql.connection.commit()
    cursor.close()

    flash("Order marked as delivered!")
    return redirect(url_for('my_orders'))

# ======================================================
# 🥛 ADMIN - MANAGE PRODUCTS
# ======================================================
@app.route('/manage_products')
def manage_products():

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("SELECT * FROM products WHERE is_deleted=0 ORDER BY product_id DESC")
    products = cursor.fetchall()
    cursor.close()

    return render_template('manage_products.html', products=products)


@app.route('/add_product', methods=['POST'])
def add_product():

    name = request.form['name']
    cost = request.form['cost']
    unit = request.form['unit']
    image = request.form['image']
    stock = request.form['stock']

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    cursor.execute("""
        INSERT INTO products (product_name, cost_per_unit, unit, image, stock_quantity)
        VALUES (%s,%s,%s,%s,%s)
    """, (name, cost, unit, image, stock))

    mysql.connection.commit()
    cursor.close()

    flash("Product added!")
    return redirect(url_for('manage_products'))


@app.route('/update_stock/<int:pid>', methods=['POST'])
def update_stock(pid):

    qty = request.form['new_stock']

    cursor = mysql.connection.cursor()
    cursor.execute("UPDATE products SET stock_quantity=stock_quantity+%s WHERE product_id=%s",
                   (qty, pid))
    mysql.connection.commit()
    cursor.close()

    flash("Stock updated!")
    return redirect(url_for('manage_products'))


@app.route('/update_price/<int:pid>', methods=['POST'])
def update_price(pid):

    new_price = request.form['new_price']

    cursor = mysql.connection.cursor()
    cursor.execute("UPDATE products SET cost_per_unit=%s WHERE product_id=%s",
                   (new_price, pid))
    mysql.connection.commit()
    cursor.close()

    flash("Price updated!")
    return redirect(url_for('manage_products'))


@app.route('/delete_product/<int:pid>')
def delete_product(pid):

    cursor = mysql.connection.cursor()
    cursor.execute("UPDATE products SET is_deleted=1 WHERE product_id=%s", (pid,))
    mysql.connection.commit()
    cursor.close()

    flash("Product removed!")
    return redirect(url_for('manage_products'))
@app.route('/view_customers')
def view_customers():
    if 'admin_id' not in session:
        return redirect(url_for('login_admin'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("SELECT customer_id, name, phone_number FROM customers ORDER BY customer_id DESC")
    customers = cursor.fetchall()
    cursor.close()

    return render_template('view_customers.html', customers=customers)
@app.route('/view_feedback')
def view_feedback():
    if 'admin_id' not in session:
        return redirect(url_for('login_admin'))

    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)

    cursor.execute("""
        SELECT 
            f.feedback_id, 
            f.rating, 
            f.comment, 
            f.created_at,
            c.name AS customer_name, 
            c.phone_number,
            o.order_id,
            GROUP_CONCAT(p.product_name SEPARATOR ', ') AS products
        FROM feedback f
        JOIN customers c ON f.customer_id = c.customer_id
        JOIN orders o ON f.order_id = o.order_id
        JOIN order_items oi ON o.order_id = oi.order_id
        JOIN products p ON oi.product_id = p.product_id
        GROUP BY f.feedback_id
        ORDER BY f.feedback_id DESC
    """)

    feedbacks = cursor.fetchall()
    cursor.close()

    return render_template('view_feedback.html', feedbacks=feedbacks)


# ======================================================
# 🚪 LOGOUT
# ======================================================
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))


# ======================================================
# RUN SERVER
# ======================================================
if __name__ == '__main__':
    app.run(debug=True)
