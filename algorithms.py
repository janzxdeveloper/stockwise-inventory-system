
# ==========================================
# STOCKWISE - DATA STRUCTURES AND ALGORITHMS
# ==========================================


# 1. LINEAR SEARCH
# Searches for a product using its name or ID.

def linear_search_products(products, keyword):

    results = []

    keyword = str(keyword).lower()

    for product in products:

        product_id = str(product["product_id"])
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

            if sorted_products[j][sort_by] > sorted_products[j + 1][sort_by]:

                sorted_products[j], sorted_products[j + 1] = (
                    sorted_products[j + 1],
                    sorted_products[j]
                )

    return sorted_products


# 3. BINARY SEARCH
# Searches for a product using its ID.
# Products must be sorted by product_id.

def binary_search_product(products, target_id):

    left = 0
    right = len(products) - 1

    while left <= right:

        middle = (left + right) // 2

        current_id = products[middle]["product_id"]

        if current_id == target_id:

            return products[middle]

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

        while (
            j >= 0
            and sorted_products[j][sort_by] > current_product[sort_by]
        ):

            sorted_products[j + 1] = sorted_products[j]

            j -= 1

        sorted_products[j + 1] = current_product

    return sorted_products
