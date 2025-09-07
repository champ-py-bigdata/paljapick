from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth import get_user_model

User = get_user_model()


class SignupForm(forms.ModelForm):
    password1 = forms.CharField(label="비밀번호", widget=forms.PasswordInput)
    password2 = forms.CharField(label="비밀번호 확인", widget=forms.PasswordInput)
    unknown_birth_time = forms.BooleanField(label="출생시각 모름", required=False)

    class Meta:
        model = User
        fields = ["email", "name", "birth_date", "birth_time", "gender", "calendar_type"]
        widgets = {
            "birth_date": forms.DateInput(attrs={"type": "date"}),
            "birth_time": forms.TimeInput(attrs={"type": "time"}),
        }

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password1") != cleaned.get("password2"):
            self.add_error("password2", "비밀번호가 일치하지 않습니다.")
        # 출생시각 모름 체크시 birth_time 제거
        if cleaned.get("unknown_birth_time"):
            cleaned["birth_time"] = None
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class EmailAuthenticationForm(AuthenticationForm):
    # 로그인 입력창이 email을 username으로 받도록
    username = forms.EmailField(label="이메일")


class ProfileUpdateForm(forms.ModelForm):
    unknown_birth_time = forms.BooleanField(label="출생시각 모름", required=False)

    class Meta:
        model = User
        fields = ["name", "birth_date", "birth_time", "gender", "calendar_type", "email"]
        widgets = {
            "birth_date": forms.DateInput(attrs={"type": "date"}),
            "birth_time": forms.TimeInput(attrs={"type": "time"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if getattr(self.instance, "birth_time", None) in (None, ""):
            self.fields["unknown_birth_time"].initial = True

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("unknown_birth_time"):
            cleaned["birth_time"] = None
        return cleaned
