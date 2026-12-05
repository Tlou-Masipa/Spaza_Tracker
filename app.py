import math
import os
import secrets
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from models import db, User, Customer, CreditTransaction, StockItem
from seed import seed_database

app = Flask(__name__)
secret_key = os.environ.get('SECRET_KEY')
if not secret_key:
    if os.environ.get('RENDER'):
        raise RuntimeError('Set the SECRET_KEY environment variable.')
    secret_key = secrets.token_hex(32)  # local use only; changes on each restart
app.config['SECRET_KEY'] = secret_key

database_url = os.environ.get('DATABASE_URL', 'sqlite:///spaza.db')
if database_url.startswith('postgres://'):
    database_url = database_url.replace('postgres://', 'postgresql://', 1)
app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

with app.app_context():
    db.create_all()
    seed_database()

# --- Access Control Helpers ---
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def owner_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get('role') != 'owner':
            flash('Owner permission required for this action.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated

# --- Authentication Routes ---
@app.route('/', methods=['GET', 'POST'])
@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            session['user_id'] = user.id
            session['username'] = user.username
            session['role'] = user.role
            flash(f'Welcome back, {user.username} ({user.role.upper()})!', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid username or password.', 'danger')

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

# --- Screen 3: Daily Summary Dashboard ---
@app.route('/dashboard')
@login_required
def dashboard():
    customers = Customer.query.all()
    total_credit_owed = sum(c.current_balance for c in customers)

    # Timestamps are assumed to be stored in UTC; South Africa is UTC+2
    sa_offset = timedelta(hours=2)
    sa_midnight = (datetime.utcnow() + sa_offset).replace(hour=0, minute=0, second=0, microsecond=0)
    day_start = sa_midnight - sa_offset
    todays_transactions = CreditTransaction.query.filter(
        CreditTransaction.timestamp >= day_start,
        CreditTransaction.timestamp < day_start + timedelta(days=1)
    ).all()

    todays_credit_given = sum(t.amount for t in todays_transactions if t.trans_type == 'credit')
    todays_payments = sum(t.amount for t in todays_transactions if t.trans_type == 'payment')

    low_stock_items = [item for item in StockItem.query.all() if item.is_low_stock]
    recent_transactions = CreditTransaction.query.order_by(CreditTransaction.timestamp.desc()).limit(8).all()

    return render_template(
        'dashboard.html',
        total_credit_owed=total_credit_owed,
        todays_credit_given=todays_credit_given,
        todays_payments=todays_payments,
        low_stock_items=low_stock_items,
        recent_transactions=recent_transactions
    )

# --- Screen 1: Customer Credit ("The Book") ---
@app.route('/credit')
@login_required
def credit():
    customers = Customer.query.order_by(Customer.current_balance.desc()).all()
    transactions = CreditTransaction.query.order_by(CreditTransaction.timestamp.desc()).limit(15).all()
    return render_template('credit.html', customers=customers, transactions=transactions)

@app.route('/credit/transaction/<int:customer_id>', methods=['POST'])
@login_required
def add_transaction(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    trans_type = request.form.get('trans_type')
    amount = request.form.get('amount', 0, type=float)
    note = request.form.get('note', '').strip()

    if trans_type not in ('credit', 'payment'):
        flash('Invalid transaction type.', 'danger')
        return redirect(url_for('credit'))

    if not math.isfinite(amount) or amount <= 0:
        flash('Amount must be greater than R0.', 'danger')
        return redirect(url_for('credit'))

    if trans_type == 'credit':
        if customer.current_balance + amount > customer.credit_limit:
            flash(f'Blocked: Exceeds {customer.alias_name} credit limit of R{customer.credit_limit:.2f}.', 'danger')
            return redirect(url_for('credit'))
        customer.current_balance += amount
    else:
        if amount > customer.current_balance + 0.005:
            flash(f'Blocked: {customer.alias_name} only owes R{customer.current_balance:.2f}.', 'danger')
            return redirect(url_for('credit'))
        customer.current_balance = max(0.0, customer.current_balance - amount)

    tx = CreditTransaction(
        customer_id=customer.id,
        trans_type=trans_type,
        amount=amount,
        note=note or ('Credit purchase' if trans_type == 'credit' else 'Cash payment'),
        logged_by=session['username']
    )
    db.session.add(tx)
    db.session.commit()
    flash(f'Recorded {trans_type} of R{amount:.2f} for {customer.alias_name}.', 'success')
    return redirect(url_for('credit'))

@app.route('/credit/customer/add', methods=['POST'])
@login_required
@owner_required
def add_customer():
    alias_name = request.form.get('alias_name', '').strip()
    credit_limit = request.form.get('credit_limit', 500.0, type=float)
    if not math.isfinite(credit_limit) or credit_limit < 0:
        flash('Enter a valid credit limit.', 'danger')
    elif alias_name:
        db.session.add(Customer(alias_name=alias_name, credit_limit=credit_limit, current_balance=0.0))
        db.session.commit()
        flash(f'Added customer {alias_name}.', 'success')
    return redirect(url_for('credit'))

@app.route('/credit/transaction/delete/<int:tx_id>', methods=['POST'])
@login_required
@owner_required
def delete_transaction(tx_id):
    tx = CreditTransaction.query.get_or_404(tx_id)
    customer = tx.customer
    if tx.trans_type == 'credit':
        customer.current_balance = max(0.0, customer.current_balance - tx.amount)
    else:
        customer.current_balance += tx.amount
    db.session.delete(tx)
    db.session.commit()
    flash('Transaction reversed and deleted by Owner.', 'warning')
    return redirect(url_for('credit'))

# --- Screen 2: End-of-Day Stock Check ---
@app.route('/stock', methods=['GET', 'POST'])
@login_required
def stock():
    items = StockItem.query.order_by(StockItem.item_name.asc()).all()
    if request.method == 'POST':
        for item in items:
            field_name = f'qty_{item.id}'
            qty = request.form.get(field_name, type=int)  # None if blank or invalid
            if qty is not None:
                item.current_qty = max(0, qty)
                item.last_updated = datetime.utcnow()
        db.session.commit()
        flash('End-of-day stock counts saved!', 'success')
        return redirect(url_for('stock'))

    return render_template('stock.html', items=items)

@app.route('/stock/add', methods=['POST'])
@login_required
@owner_required
def add_stock_item():
    item_name = request.form.get('item_name', '').strip()
    current_qty = max(0, request.form.get('current_qty', 0, type=int))
    min_threshold = max(0, request.form.get('min_threshold', 5, type=int))
    if item_name:
        db.session.add(StockItem(item_name=item_name, current_qty=current_qty, min_threshold=min_threshold))
        db.session.commit()
        flash(f'Added stock item: {item_name}.', 'success')
    return redirect(url_for('stock'))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)
