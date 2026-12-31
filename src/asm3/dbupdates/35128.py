from asm3.dbupdate import add_column, execute

add_column(dbo, "onlineformfield", "AnimalFlag", dbo.type_shorttext)
execute(dbo, "UPDATE onlineformfield SET AnimalFlag = ''")
