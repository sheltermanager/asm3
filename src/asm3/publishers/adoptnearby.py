
import asm3.configuration
import asm3.i18n
import asm3.medical
import asm3.utils

from .base import AbstractPublisher
from asm3.sitedefs import ADOPTNEARBY_URL, SERVICE_URL
from asm3.typehints import Database, Dict, List, PublishCriteria, ResultRow


class AdoptNearbyPublisher(AbstractPublisher):
    """
    Handles publishing to www.adoptnearby.org.
    No removals are required. We simply send what we have for adoption and missing, 
    previously published animals are removed at their end.
    """
    def __init__(self, dbo: Database, publishCriteria: PublishCriteria) -> None:
        publishCriteria.uploadDirectly = True
        AbstractPublisher.__init__(self, dbo, publishCriteria)
        self.initLog("adoptnearby", "AdoptNearby Publisher")

    def anHairLength(self, coattype: str) -> str:
        """
        Returns a valid hair length entry for adoptnearby.
        """
        if coattype in ("Hairless", "Short", "Medium", "Long"):
            return coattype
        return ""

    def run(self) -> None:
        
        self.log("AdoptNearby starting...")

        apikey = asm3.configuration.adoptnearby_key(self.dbo)

        if self.isPublisherExecuting(): return
        self.updatePublisherProgress(0)
        self.setLastError("")
        self.setStartPublishing()

        if not self.isChangedSinceLastPublish():
            self.logSuccess("No animal/movement changes have been made since last publish")
            self.setLastError("No animal/movement changes have been made since last publish", log_error = False)
            self.cleanup()
            return

        animals = self.getMatchingAnimals(includeAdditionalFields=True)
        processed = []

        # Log that there were no animals, we still need to check
        # previously sent listings
        if len(animals) == 0:
            self.log("No animals found to publish.")

        headers = { 
            "Authorization": f"Bearer {apikey}",
            "Content-Type": "application/json"
        }

        url = ADOPTNEARBY_URL
        animalslist = []
        anCount = 0
        for an in animals:
            anCount += 1
            self.updatePublisherProgress(self.getProgress(anCount, len(animals)))
            # If the user cancelled, stop now
            if self.shouldStopPublishing(): 
                self.stopPublishing()
                return
            animal = self.processAnimal(an)
            if animal["photos"]:
                animalslist.append(animal)
                processed.append(an)
                self.log("Processing: %s: %s (%d of %d)" % ( an["SHELTERCODE"], an["ANIMALNAME"], anCount, len(animals)))
            else:
                self.log("Ignoring: %s: %s (%d of %d) - No photo" % ( an["SHELTERCODE"], an["ANIMALNAME"], anCount, len(animals)))

        data = {
            "animals": animalslist
        }
        jsondata = asm3.utils.json(data)
        self.log("Sending PUT to %s." % (url))
        r = asm3.utils.put_json(url, jsondata, headers=headers)

        if r["status"] != 200:
            self.logError("HTTP %d, headers: %s, response: %s" % (r["status"], r["headers"], r["response"]))
        else:
            self.logSuccess("HTTP %d, headers: %s, response: %s" % (r["status"], r["headers"], r["response"]))
            # Mark sent animals published
            self.markAnimalsPublished(processed, first=True)

        self.cleanup()

    def processAnimal(self, an: ResultRow) -> Dict:
        """ Processes an animal record and returns a data dictionary to upload as JSON """
        o = {
            "id": an.SHELTERCODE,
            "name": an.ANIMALNAME,
            "species": an.SPECIESNAME,
            "photos": self.getPhotoUrls(an.ID),
            "breed": an.BREEDNAME,
            "age": an.AGEGROUP,
            "sex": an.SEXNAME,
            "size": an.SIZENAME,
            "description": an.ANIMALCOMMENTS,
            "url": f"{SERVICE_URL}?account={self.dbo.name()}&method=animal_view&animalid={an.ID}",
            "specialNeeds": an.HASSPECIALNEEDS == 1,
            "altered": an.NEUTERED == 1,
            "shotsCurrent": asm3.medical.get_vaccinated(self.dbo, an.ID),
            "declawed": an.DECLAWED == 1,
            "adoptionFee": an.FEE / 100,
            "ageText": an.ANIMALAGE

        }
        if an.ISGOODWITHCHILDREN < 2:
            o["goodWithKids"] = an.ISGOODWITHCHILDREN == 0
        if an.ISGOODWITHDOGS < 2:
            o["goodWithDogs"] = an.ISGOODWITHDOGS == 0
        if an.ISGOODWITHCATS < 2:
            o["goodWithCats"] = an.ISGOODWITHCATS == 0
        if an.ISHOUSETRAINED < 2:
            o["housetrained"] = an.ISHOUSETRAINED == 0
        coattype = self.anHairLength(an.COATTYPENAME)
        if coattype: o["coat"] = coattype

        return o


