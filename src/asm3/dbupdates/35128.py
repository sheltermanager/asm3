from asm3.dbupdate import add_column, execute

# Add users.EnableSSO for single sign-on
add_column(dbo, "users", "EnableSSO", dbo.type_integer)
execute(dbo,"UPDATE users SET EnableSSO=0")
