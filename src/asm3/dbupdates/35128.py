from asm3.dbupdate import add_column, execute

add_column(dbo, "voucher", "ExpirationDays", dbo.type_integer)
execute(dbo, "UPDATE voucher SET ExpirationDays = 0")
