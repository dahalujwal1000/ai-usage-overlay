%global debug_package %{nil}
Name: ai-usage-overlay
Version: 0.3.2
Release: 1
Summary: Floating desktop usage and approval panel for coding assistants
License: MIT AND OFL-1.1
URL: https://github.com/dahalujwal1000/ai-usage-overlay
Source0: AI-Usage-Overlay-Linux-x64-%{version}.tar.gz
ExclusiveArch: x86_64
Requires: python3 >= 3.10
Requires: python3-gobject, python3-cairo, gtk3, gobject-introspection, fontconfig, xorg-x11-server-Xwayland

%description
Monitor coding assistant quotas, completed turns and permission requests.

%prep
%setup -q -n %{name}

%install
app=%{buildroot}%{_libexecdir}/%{name}
mkdir -p "$app" %{buildroot}%{_datadir}/applications
for file in *.py; do
    case "$file" in test_*) continue ;; esac
    install -m 0644 "$file" "$app/"
done
cp -r fonts "$app/"
install -m 0644 opencode-plugin.js "$app/"
install -m 0755 overlay-reader "$app/"
cat > %{buildroot}%{_datadir}/applications/%{name}.desktop <<DESKTOP
[Desktop Entry]
Type=Application
Name=AI Usage Overlay
Exec=/usr/bin/python3 %{_libexecdir}/%{name}/start.py
Icon=utilities-system-monitor
Terminal=false
Categories=Development;
DESKTOP

%files
%license LICENSE
%doc README.md
%{_libexecdir}/%{name}
%{_datadir}/applications/%{name}.desktop
