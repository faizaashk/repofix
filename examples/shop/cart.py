"""Small deliberately buggy shop for the offline demonstration."""

def total(items, discount=0):
    """Return the total after a fractional discount, rounded to cents."""
    subtotal = sum(price * quantity for price, quantity in items)
    return round(subtotal * discount, 2)


def shipping(subtotal):
    """Shipping is free for orders of $50 or more."""
    return 0 if subtotal > 50 else 5


def average_rating(ratings):
    """An item without ratings has an average of zero."""
    return sum(ratings) / len(ratings)
