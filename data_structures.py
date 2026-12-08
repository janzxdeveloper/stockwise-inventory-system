
# ==========================================
# STOCKWISE - DATA STRUCTURES
# ==========================================


# 1. LIST
# Stores product records.

def create_product_list(products):

    product_list = []

    for product in products:
        product_list.append(product)

    return product_list


# 2. DICTIONARY (HASH TABLE)
# Stores products using Product ID as the key.

def create_product_hash_table(products):

    product_table = {}

    for product in products:
        product_table[product["product_id"]] = product

    return product_table


def hash_search_product(product_table, product_id):

    return product_table.get(product_id)


# 3. QUEUE (FIFO)
# First In, First Out.
# Used to process pending stock transactions.

class TransactionQueue:

    def __init__(self):
        self.queue = []

    def enqueue(self, transaction):
        self.queue.append(transaction)

    def dequeue(self):

        if self.is_empty():
            return None

        return self.queue.pop(0)

    def peek(self):

        if self.is_empty():
            return None

        return self.queue[0]

    def is_empty(self):
        return len(self.queue) == 0

    def size(self):
        return len(self.queue)

    def display(self):
        return list(self.queue)


# 4. STACK (LIFO)
# Last In, First Out.
# Used to organize recently processed transactions.

class TransactionStack:

    def __init__(self):
        self.stack = []

    def push(self, transaction):
        self.stack.append(transaction)

    def pop(self):

        if self.is_empty():
            return None

        return self.stack.pop()

    def peek(self):

        if self.is_empty():
            return None

        return self.stack[-1]

    def is_empty(self):
        return len(self.stack) == 0

    def size(self):
        return len(self.stack)

    def display(self):
        return list(reversed(self.stack))
