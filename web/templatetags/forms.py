"""폼 필드를 우리 입력 스타일(.input)로 그린다 (allauth 화면, web/templates/allauth/elements/fields.html)."""

from django import template

register = template.Library()


@register.filter
def as_input(field, described_by: str = ""):
    """BoundField → class="input"인 위젯. 오류가 있으면 aria-invalid, 도움말·오류와 aria-describedby로 잇는다."""
    attrs = dict(field.field.widget.attrs)
    if field.widget_type not in ("checkbox", "radioselect", "hidden"):
        attrs["class"] = (attrs.get("class", "") + " input").strip()
    ids = [i for i in (described_by.split() if described_by else []) if i]
    if field.errors:
        attrs["aria-invalid"] = "true"
        ids.append(f"{field.auto_id}-errors")
    if field.help_text:
        ids.append(f"{field.auto_id}-help")
    if ids:
        attrs["aria-describedby"] = " ".join(ids)
    return field.as_widget(attrs=attrs)
