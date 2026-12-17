def discounted(price, percent, coupon=False):
    if coupon:
        price = price * (1 - percent / 100)
    return price * (1 - percent / 100)
