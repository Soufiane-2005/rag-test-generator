def get_discount_rate(customer_type):
    if customer_type == "vip":
        return 0.20
    elif customer_type == "member":
        return 0.10
    else:
        return 0.0


def calculate_total_price(price, quantity, customer_type):
    if price < 0:
        raise ValueError("negative price")
    discount = get_discount_rate(customer_type)
    return price * quantity * (1 - discount)
