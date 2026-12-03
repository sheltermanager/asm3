
import asm3.configuration
import asm3.i18n
import asm3.users
import asm3.utils

from .base import AbstractPublisher, get_microchip_data
from asm3.sitedefs import FI_NANO_BASE_URL
from asm3.typehints import Database, Dict, PublishCriteria, ResultRow

import sys

class FiNanoPublisher(AbstractPublisher):
    """
    Handles updating animal microchips with Fi Nano
    """
    def __init__(self, dbo: Database, publishCriteria: PublishCriteria) -> None:
        publishCriteria.uploadDirectly = True
        publishCriteria.thumbnails = False
        AbstractPublisher.__init__(self, dbo, publishCriteria)
        self.initLog("finano", "Fi Nano Publisher")

    def run(self) -> None:
        
        self.log("Fi Nano Publisher starting...")

        if self.isPublisherExecuting(): return
        self.updatePublisherProgress(0)
        self.setLastError("")
        self.setStartPublishing()

        chipprefix = ["0","1","2","3","4","5","6","7","8","9"] # Any chip

        animals = get_microchip_data(self.dbo, chipprefix, "finano", allowintake = False)
        if len(animals) == 0:
            self.setLastError("No microchips found to register.")
            return
        
        # Make sure we don't try to register too many chips
        if self.checkMicrochipLimit(animals): return

        anCount = 0
        processed_animals = []
        for an in animals:
            try:
                anCount += 1
                self.log("Processing: %s: %s (%d of %d)" % ( an["SHELTERCODE"], an["ANIMALNAME"], anCount, len(animals)))
                self.updatePublisherProgress(self.getProgress(anCount, len(animals)))

                # If the user cancelled, stop now
                if self.shouldStopPublishing():
                    self.stopPublishing()
                    return

                if not self.validate(an): continue
                fields = self.processAnimal(an)

                token = asm3.configuration.fi_nano_token(self.dbo)
                headers = {
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json"
                }

                self.log("HTTP POST request %s: %s" % (FI_NANO_BASE_URL, str(fields)))
                r = asm3.utils.post_form(FI_NANO_BASE_URL, fields, headers)
                self.log("HTTP response: %s" % r["response"])

                # Return value is an XML fragment, look for "Registration completed successfully"
                if r["response"].find("successfully") != -1:
                    self.log("successful response, marking processed")
                    processed_animals.append(an)
                    # Mark success in the log
                    self.logSuccess("Processed: %s: %s (%d of %d)" % ( an["SHELTERCODE"], an["ANIMALNAME"], anCount, len(animals)))

                # If AVID tell us the microchip is already registered, attempt to re-register
                # elif r["response"].find("already registered") != -1:
                #     if avidrereg:
                #         self.log("microchip already registered response, re-registering")

                #         pdfname = "%s-%s-%s.pdf" % (asm3.i18n.format_date(asm3.i18n.now(self.dbo.timezone), "%Y%m%d"), orgserial, an["IDENTICHIPNUMBER"])
                #         fields["filenameupload"] = pdfname
                #         pdf = self.reregistrationPDF(fields, user[0]["SIGNATURE"], user[0]["REALNAME"], orgname, orgaddress, orgtown, orgcounty, orgpostcode)
                #         self.log("generated re-registration PDF %s (%d bytes)" % (pdfname, len(pdf)))

                #         reregurl = PETTRAC_UK_POST_URL.replace("onlineregistration", "onlinereregistration")
                #         self.log("HTTP multipart POST request %s: %s" % (reregurl, str(fields)))
                #         r = asm3.utils.post_multipart(reregurl, fields, { pdfname: (pdfname, pdf, "application/pdf" )} )
                #         self.log("HTTP response: %s" % r["response"])

                #         if r["response"].find("successfully") != -1:
                #             self.log("successful re-registration response, marking processed")
                #             processed_animals.append(an)
                #             # Mark success in the log
                #             self.logSuccess("Processed: %s: %s (%d of %d) (rereg)" % ( an["SHELTERCODE"], an["ANIMALNAME"], anCount, len(animals)))
                #         else:
                #             self.logError("Problem with data encountered, not marking processed")
                #     else:
                #         self.logError("re-registration support is disabled, marking processed for compatibility")
                #         processed_animals.append(an)
                # # There's a problem with the data we sent, flag it
                else:
                    self.logError("Problem with data encountered, not marking processed")

            except Exception as err:
                self.logError("Failed processing animal: %s, %s" % (str(an["SHELTERCODE"]), err), sys.exc_info())

        if len(processed_animals) > 0:
            self.log("successfully processed %d animals, marking sent" % len(processed_animals))
            self.markAnimalsPublished(processed_animals)

        self.saveLog()
        self.setPublisherComplete()

    def processAnimal(self, an: ResultRow) -> Dict:
        """ Generate a dictionary of data to post from an animal record """
        
        speciesname = "OTHER"
        if an.SPECIESNAME.lower() in ("cat", "dog"): speciesname = an.SPECIESNAME.upper()
        
        gender = an.SEXNAME.upper()

        phonenumber = an.CURRENTOWNERMOBILETELEPHONE
        if phonenumber == "":
            phonenumber = an.CURRENTOWNERHOMETELEPHONE
        if phonenumber == "":
            phonenumber = an.CURRENTOWNERWORKTELEPHONE


        # Build the animal POST data
        fields = {
            "pet_name": an.ANIMALNAME,
            "owner_first_name": an.CURRENTOWNERFORENAMES,
            "owner_last_name": an.CURRENTOWNERSURNAME,
            "species": speciesname,#| enum | `DOG`, `CAT`, or `OTHER` (case-insensitive) |
            "gender": gender,#| enum | `MALE` or `FEMALE` (case-insensitive) |
            "year_of_birth": an.DATEOFBIRTH.year,#| integer | `1990`–current year |
            "owner_email": an.CURRENTOWNEREMAILADDRESS,#| string | Valid email address |
            "owner_phone": phonenumber,#| string | Valid phone number — a US number may be sent as 10 digits, otherwise use E.164 form (e.g. `+15035550106`) |
            "microchip_id": an.IDENTICHIPNUMBER.upper()#| string | Microchip serial number; normalized to uppercase |
        }

        return fields

    def validate(self, an: ResultRow) -> bool:
        """ Validate an animal record is ok to send """
        # Validate certain items aren't blank so we aren't registering bogus data
        if asm3.utils.nulltostr(an.CURRENTOWNERADDRESS).strip() == "":
            self.logError("Address for the new owner is blank, cannot process")
            return False 

        if asm3.utils.nulltostr(an.CURRENTOWNERPOSTCODE).strip() == "":
            self.logError("Postal code for the new owner is blank, cannot process")
            return False

        # Make sure the length is actually suitable
        if not len(an.IDENTICHIPNUMBER) in (9, 10, 15):
            self.logError("Microchip length is not 9, 10 or 15, cannot process")
            return False

        # Make sure the animal's gender is known
        if an.SEXNAME.upper() not in ("MALE", "FEMALE"):
            self.logError("Gender unknown, cannot process")
            return False
    
        return True


