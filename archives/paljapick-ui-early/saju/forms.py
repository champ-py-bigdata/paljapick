# saju/forms.py
from django import forms

class OnetimeSajuForm(forms.Form):
    name = forms.CharField(label="이름", max_length=50)
    birth_date = forms.DateField(label="생년월일", widget=forms.DateInput(attrs={"type": "date"}))
    birth_time = forms.TimeField(label="출생시각", required=False, widget=forms.TimeInput(attrs={"type": "time"}))
    unknown_birth_time = forms.BooleanField(label="출생시각 모름", required=False)
    gender = forms.ChoiceField(label="성별", choices=(("M","남"),("F","여")))
    calendar_type = forms.ChoiceField(label="양/음력", choices=(("SOLAR","양력"),("LUNAR","음력")))

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("unknown_birth_time"):
            cleaned["birth_time"] = None
        return cleaned
