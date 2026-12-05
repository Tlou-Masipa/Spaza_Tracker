#import the following libraries
from models import db, User, Customer, CreditTransaction, StockItem

def seed_database():
    #prevent dublicates
    if User.query.first():
        return
    #create test Accounts for Assesors
    owner = User(username = 'owner_demo', role = 'owner')
    owner.set_password("owner_password")#create a password for the owner account

    staff = User(username = 'staff_demo', role = 'staff')
    staff.set_password("staff")#create a password for the staff account

    db.session.add_all([owner , staff])#add the accounts to the database
    db.session.commit()#commit the changes to the database

    #create Fictional Customers
    cust1 = Customer(alias_name = 'Test Customer A (Lesiba M)', credit_limit = 500.00 , current_balance = 124.00)
    cust2 = Customer(alias_name = 'Test Customer B (Mpho M)', credit_limit = 300.00 , current_balance = 50.00)
    cust3 = Customer(alias_name = 'Test Customer C (Thandi S)', credit_limit = 400.00 , current_balance = 200.00)

    db.session.add_all([cust1, cust2, cust3])#add the customers to the database
    db.session.flush()#Get customer IDs before committing to the database

    #create Fictional Credit Transactions
    trans1 = CreditTransaction(customer_id = cust1.id, trans_type = 'credit', amount = 100.00, note = 'Maize meal , cooking oil , sugar', logged_by = 'staff_demo')
    trans2 = CreditTransaction(customer_id = cust2.id, trans_type = 'credit', amount = 250.00, note = 'Rice , sugar', logged_by = 'staff_demo')
    trans3 = CreditTransaction(customer_id = cust2.id, trans_type = 'payment', amount = 200.00, note = 'partial payment', logged_by = 'staff_demo')

    db.session.add_all([trans1, trans2, trans3])#add the transactions to the database

    # 4. Sample Stock Items (Mix of Healthy and Low Stock Items)
    items = [
        StockItem(item_name = 'Maize Meal', current_qty = 50, min_threshold = 20),
        StockItem(item_name = 'Cooking Oil', current_qty = 30, min_threshold = 10),
        StockItem(item_name = 'Sugar', current_qty = 15, min_threshold = 10),  # Low stock
        StockItem(item_name = 'Rice', current_qty = 5, min_threshold = 10),  # Low stock
        StockItem(item_name = 'Tea', current_qty = 25, min_threshold = 10)
    ]

    db.session.add_all(items)
    db.session.commit()
    print("Database seeded successfully with test data.")
