
# ==========================================
# STOCKWISE - DATA STRUCTURES AND ALGORITHMS
# ==========================================


# 1. LINEAR SEARCH
# Searches for a product using its name or ID.

def linear_search_products(products, keyword):

    results = []

    keyword = str(keyword).strip().lower()

    for product in products:

        product_id = str(product["product_id"]).lower()
        product_name = str(product["product_name"]).lower()

        if keyword in product_id or keyword in product_name:
            results.append(product)

    return results


# 2. BUBBLE SORT
# Sorts products by name, price, or quantity.

def bubble_sort_products(products, sort_by):

    sorted_products = list(products)

    n = len(sorted_products)

    for i in range(n):

        for j in range(0, n - i - 1):

            value1 = sorted_products[j][sort_by]
            value2 = sorted_products[j + 1][sort_by]

            if isinstance(value1, str) and isinstance(value2, str):
                should_swap = value1.lower() > value2.lower()
            else:
                should_swap = value1 > value2

            if should_swap:

                sorted_products[j], sorted_products[j + 1] = (
                    sorted_products[j + 1],
                    sorted_products[j]
                )

    return sorted_products


# 3. BINARY SEARCH
# Searches for a product using its ID.
# Products must be sorted by product_id.

def binary_search_product(products, target_id):

    sorted_products = sorted(
        products,
        key=lambda product: int(product["product_id"])
    )

    target_id = int(target_id)

    left = 0
    right = len(sorted_products) - 1

    while left <= right:

        middle = (left + right) // 2

        current_id = int(sorted_products[middle]["product_id"])

        if current_id == target_id:

            return sorted_products[middle]

        elif current_id < target_id:

            left = middle + 1

        else:

            right = middle - 1

    return None


# 4. INSERTION SORT
# Sorts products by name, price, or quantity.

def insertion_sort_products(products, sort_by):

    sorted_products = list(products)

    for i in range(1, len(sorted_products)):

        current_product = sorted_products[i]

        j = i - 1

        while j >= 0:

            previous_value = sorted_products[j][sort_by]
            current_value = current_product[sort_by]

            if isinstance(previous_value, str) and isinstance(current_value, str):
                should_shift = previous_value.lower() > current_value.lower()
            else:
                should_shift = previous_value > current_value

            if not should_shift:
                break

            sorted_products[j + 1] = sorted_products[j]

            j -= 1

        sorted_products[j + 1] = current_product

    return sorted_products
