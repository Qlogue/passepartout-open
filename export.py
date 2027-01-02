"""Print the sign-up list as CSV. Run on the server: python export.py"""

from passepartout.infrastructure import quota as free

print("email,signed_up,wants_pricing")
for email, day, pricing in free.db.execute("select email, day, pricing from signups order by day"):
    safe = "'" + email if email[0] in "=+-@" else email  # stops spreadsheet formulas
    print(f'"{safe.replace(chr(34), "")}",{day},{"yes" if pricing else "no"}')
