def calculate_discount(price, discount):
    if price < 0:
        raise ValueError("Price cannot be negative")

    if discount < 0 or discount > 100:
        raise ValueError("Invalid discount")

    if price == 0:
        return 0

    return price * (1 - discount / 100)
