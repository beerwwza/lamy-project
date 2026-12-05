from django import template

register = template.Library()


def hours_to_hm(value):
    """ชั่วโมงทศนิยม -> ข้อความ 'X ชม. Y นาที' (12.5 = 12 ชม. 30 นาที, 12.8 = 12 ชม. 48 นาที)
       ปัดเป็นนาทีที่ใกล้ที่สุด; ค่าว่างคืนสตริงว่าง"""
    if value is None or value == '':
        return ''
    try:
        total_min = round(float(value) * 60)
    except (TypeError, ValueError):
        return ''
    h, m = divmod(total_min, 60)
    if h and m:
        return f'{h} ชม. {m} นาที'
    if h:
        return f'{h} ชม.'
    if m:
        return f'{m} นาที'
    return '0 ชม.'


@register.filter(name='hm')
def hm_filter(value):
    return hours_to_hm(value)
